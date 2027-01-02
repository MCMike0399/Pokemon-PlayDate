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
# CeruleanStory.actorMetadata. Bill's ticket shows the east cop and hides the
# doorstep cop. Until then that cop is the only walk onto the south door.
CERULEAN_GUARD_VISIBILITY = (
    ("pokered:CERULEAN_CITY:objects:6", "EVENT_GOT_SS_TICKET", True),
    ("pokered:CERULEAN_CITY:objects:11", "EVENT_GOT_SS_TICKET", False),
)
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
SUPER_POTION_HEAL = 50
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
    "pokered:BILLS_HOUSE", "pokered:CERULEAN_TRASHED_HOUSE", "pokered:BIKE_SHOP",
    "pokered:ROUTE_5", "pokered:ROUTE_5_GATE", "pokered:DAYCARE",
    "pokered:UNDERGROUND_PATH_ROUTE_5", "pokered:UNDERGROUND_PATH_NORTH_SOUTH",
}
# Route 6 and everything south of it heals at Vermilion. The underground's
# north half still walks back to Cerulean.
VERMILION_SIDE = {
    "pokered:ROUTE_6", "pokered:ROUTE_6_GATE", "pokered:UNDERGROUND_PATH_ROUTE_6",
    "pokered:VERMILION_CITY", "pokered:VERMILION_POKECENTER", "pokered:VERMILION_MART",
    "pokered:VERMILION_DOCK", "pokered:VERMILION_GYM", "pokered:VERMILION_PIDGEY_HOUSE",
    "pokered:VERMILION_TRADE_HOUSE", "pokered:VERMILION_OLD_ROD_HOUSE",
    "pokered:POKEMON_FAN_CLUB", "pokered:ROUTE_11", "pokered:ROUTE_11_GATE_1F",
    "pokered:ROUTE_11_GATE_2F", "pokered:DIGLETTS_CAVE", "pokered:DIGLETTS_CAVE_ROUTE_11",
    "pokered:DIGLETTS_CAVE_ROUTE_2", "pokered:SS_ANNE_1F", "pokered:SS_ANNE_2F",
    "pokered:SS_ANNE_3F", "pokered:SS_ANNE_B1F", "pokered:SS_ANNE_BOW",
    "pokered:SS_ANNE_CAPTAINS_ROOM", "pokered:SS_ANNE_KITCHEN",
    "pokered:SS_ANNE_1F_ROOMS", "pokered:SS_ANNE_2F_ROOMS", "pokered:SS_ANNE_B1F_ROOMS",
}
# East of Cerulean. The sides stay disjoint from each other and from the
# earlier roads, so a Vermilion walk never heals at Lavender or Celadon.
ROCK_TUNNEL_SIDE = {
    "pokered:ROUTE_9", "pokered:ROUTE_10", "pokered:ROCK_TUNNEL_1F",
    "pokered:ROCK_TUNNEL_B1F", "pokered:ROCK_TUNNEL_POKECENTER", "pokered:POWER_PLANT",
}
LAVENDER_SIDE = {
    "pokered:LAVENDER_TOWN", "pokered:LAVENDER_POKECENTER", "pokered:LAVENDER_MART",
    "pokered:ROUTE_8", "pokered:ROUTE_8_GATE", "pokered:UNDERGROUND_PATH_ROUTE_8",
    "pokered:POKEMON_TOWER_1F", "pokered:POKEMON_TOWER_2F", "pokered:POKEMON_TOWER_3F",
    "pokered:POKEMON_TOWER_4F", "pokered:POKEMON_TOWER_5F", "pokered:POKEMON_TOWER_6F",
    "pokered:POKEMON_TOWER_7F", "pokered:MR_FUJIS_HOUSE", "pokered:LAVENDER_CUBONE_HOUSE",
    "pokered:NAME_RATERS_HOUSE",
}
CELADON_SIDE = {
    "pokered:ROUTE_7", "pokered:ROUTE_7_GATE", "pokered:UNDERGROUND_PATH_ROUTE_7",
    "pokered:UNDERGROUND_PATH_WEST_EAST", "pokered:CELADON_CITY", "pokered:CELADON_GYM",
    "pokered:CELADON_POKECENTER", "pokered:CELADON_MART_1F", "pokered:CELADON_MART_2F",
    "pokered:CELADON_MART_3F", "pokered:CELADON_MART_4F", "pokered:CELADON_MART_5F",
    "pokered:CELADON_MART_ROOF", "pokered:CELADON_MART_ELEVATOR", "pokered:CELADON_DINER",
    "pokered:CELADON_MANSION_1F", "pokered:CELADON_MANSION_2F", "pokered:CELADON_MANSION_3F",
    "pokered:CELADON_MANSION_ROOF", "pokered:CELADON_MANSION_ROOF_HOUSE",
    "pokered:CELADON_CHIEF_HOUSE", "pokered:GAME_CORNER", "pokered:GAME_CORNER_PRIZE_ROOM",
    "pokered:CELADON_HOTEL",
}
# Hideout floors heal at Celadon. Game Corner stays on CELADON_SIDE.
HIDEOUT_SIDE = {
    "pokered:ROCKET_HIDEOUT_B1F", "pokered:ROCKET_HIDEOUT_B2F",
    "pokered:ROCKET_HIDEOUT_B3F", "pokered:ROCKET_HIDEOUT_B4F",
    "pokered:ROCKET_HIDEOUT_ELEVATOR",
}
# The eastern road still uses Lavender. Fuchsia city is the next side.
ROAD_SIDE = {
    "pokered:ROUTE_12", "pokered:ROUTE_12_GATE_1F", "pokered:ROUTE_12_GATE_2F",
    "pokered:ROUTE_13", "pokered:ROUTE_14", "pokered:ROUTE_15",
    "pokered:ROUTE_15_GATE_1F", "pokered:ROUTE_15_GATE_2F",
}
FUCHSIA_SIDE = {
    "pokered:FUCHSIA_CITY", "pokered:FUCHSIA_POKECENTER", "pokered:FUCHSIA_MART",
    "pokered:FUCHSIA_GYM", "pokered:WARDENS_HOUSE", "pokered:FUCHSIA_GOOD_ROD_HOUSE",
    "pokered:SAFARI_ZONE_GATE", "pokered:SAFARI_ZONE_CENTER", "pokered:SAFARI_ZONE_EAST",
    "pokered:SAFARI_ZONE_NORTH", "pokered:SAFARI_ZONE_WEST", "pokered:SAFARI_ZONE_SECRET_HOUSE",
}
# The east walk. SS Anne, Diglett's Cave, Route 11, and the Saffron gates are
# closer than Rock Tunnel, so a full Kanto search fills the 2048-node budget
# and spends the slice clock before the first step. The mart elevator and the
# Power Plant stay out; their doors are already skipped.
EAST_CORRIDOR = frozenset({
    "pokered:VERMILION_GYM", "pokered:VERMILION_CITY", "pokered:VERMILION_POKECENTER",
    "pokered:VERMILION_MART", "pokered:ROUTE_6", "pokered:UNDERGROUND_PATH_ROUTE_6",
    "pokered:UNDERGROUND_PATH_NORTH_SOUTH", "pokered:UNDERGROUND_PATH_ROUTE_5",
    "pokered:ROUTE_5", "pokered:CERULEAN_CITY", "pokered:CERULEAN_POKECENTER",
    "pokered:CERULEAN_MART", "pokered:ROUTE_9", "pokered:ROUTE_10",
    "pokered:ROCK_TUNNEL_POKECENTER", "pokered:ROCK_TUNNEL_1F", "pokered:ROCK_TUNNEL_B1F",
    "pokered:LAVENDER_TOWN", "pokered:LAVENDER_POKECENTER", "pokered:LAVENDER_MART",
    "pokered:ROUTE_8", "pokered:UNDERGROUND_PATH_ROUTE_8", "pokered:UNDERGROUND_PATH_WEST_EAST",
    "pokered:UNDERGROUND_PATH_ROUTE_7", "pokered:ROUTE_7", "pokered:CELADON_CITY",
    "pokered:CELADON_POKECENTER", "pokered:CELADON_GYM", "pokered:CELADON_MART_1F",
    "pokered:CELADON_MART_2F", "pokered:CELADON_MART_3F", "pokered:CELADON_MART_4F",
    "pokered:CELADON_MART_5F", "pokered:CELADON_MART_ROOF",
})
# Cut targets in walk order. Field cells are unpadded; padding is added to x.
# A trainer who is still standing can close the shortest gap. The walk cuts
# the tree it can step through, which may be a later tree on this map.
EAST_CUT_ORDER = (
    ("pokered:CERULEAN_CITY", 19, 28),
    ("pokered:ROUTE_9", 5, 8),
    ("pokered:ROUTE_8", 41, 10),
    ("pokered:ROUTE_8", 29, 12),
    ("pokered:CELADON_CITY", 35, 32),
    ("pokered:CELADON_CITY", 47, 20),
    ("pokered:CELADON_GYM", 5, 7),
    ("pokered:CELADON_GYM", 2, 4),
    ("pokered:CELADON_GYM", 7, 5),
)
# Stairs only. The elevator and the city roof door stay out of ordinary trips.
MART_STAIRS = {
    "CELADON_MART_1F": frozenset({1, 2, 3, 4, 5}),
    "CELADON_MART_2F": frozenset({1, 2}),
    "CELADON_MART_3F": frozenset({1, 2}),
    "CELADON_MART_4F": frozenset({1, 2}),
    "CELADON_MART_5F": frozenset({1, 2}),
    "CELADON_MART_ROOF": frozenset({1}),
}
THIRSTY_DESTINATIONS = frozenset({
    "ROUTE_5_GATE", "ROUTE_6_GATE", "ROUTE_7_GATE", "ROUTE_8_GATE", "SAFFRON_CITY",
})
EAST_TRAINER_MAPS = frozenset({
    "pokered:ROUTE_9", "pokered:ROUTE_10", "pokered:ROCK_TUNNEL_1F",
    "pokered:ROCK_TUNNEL_B1F", "pokered:ROUTE_8", "pokered:ROUTE_7",
    "pokered:LAVENDER_TOWN", "pokered:CELADON_CITY", "pokered:CELADON_GYM",
})
# Hideout, the tower, the eastern road, and Koga. The tower rival is not a
# content-cache row; the story package builds that team from the starter.
FUCHSIA_TRAINER_MAPS = frozenset({
    "pokered:GAME_CORNER",
    "pokered:ROCKET_HIDEOUT_B1F", "pokered:ROCKET_HIDEOUT_B2F",
    "pokered:ROCKET_HIDEOUT_B3F", "pokered:ROCKET_HIDEOUT_B4F",
    "pokered:POKEMON_TOWER_3F", "pokered:POKEMON_TOWER_4F", "pokered:POKEMON_TOWER_5F",
    "pokered:POKEMON_TOWER_6F", "pokered:POKEMON_TOWER_7F",
    "pokered:ROUTE_12", "pokered:ROUTE_13", "pokered:ROUTE_14", "pokered:ROUTE_15",
    "pokered:FUCHSIA_GYM",
})
GUARD_DRINK_FLAG = "pokered:wStatusFlags1:BIT_GAVE_SAFFRON_GUARDS_DRINK"
GUARD_DRINKS = ("freshWater", "sodaPop", "lemonade")
DARK_TUNNELS = ("pokered:ROCK_TUNNEL_1F", "pokered:ROCK_TUNNEL_B1F")
# 2F has no plain Potion, Repel, or Poké Ball. Status stays under a small
# reserve. The optional stock keeps a few thousand yen for a blackout.
MART_STATUS = (("burnHeal", 5, 200), ("antidote", 5, 200))
MART_OPTIONAL = (("superPotion", 4, 2000), ("superRepel", 3, 2000), ("greatBall", 5, 2000))
# Potions are a Cerulean Mart item. Vermilion sells Repels, not Potions.
ROAD_POTIONS = 10
REPEL_STOCK = 5
ANNE_RIVAL = sid("SS_ANNE_2F", 2)
SURGE = sid("VERMILION_GYM", 1)
ERIKA = sid("CELADON_GYM", 1)
KOGA = sid("FUCHSIA_GYM", 1)
TOWER_RIVAL = sid("POKEMON_TOWER_2F", 1)
GIOVANNI = sid("ROCKET_HIDEOUT_B4F", 1)
# B1F Jr. Trainer with Oddish and Bulbasaur. Her sight is the only way through.
GRASS_WALL = sid("ROCK_TUNNEL_B1F", 6)
CAPTAIN = sid("SS_ANNE_CAPTAINS_ROOM", 1)
THIEF = sid("CERULEAN_CITY", 2)
SAILOR = sid("VERMILION_CITY", 3)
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
    """calcDamage with no crit, weather, burn, or ability. Rolls are 85..100.

    A status move has power 0 and deals no damage. The +2 term is only for a
    move that already has power.
    """
    if power <= 0 or effectiveness == 0:
        return 0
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


def _hit_could_ko(my_hp, hits):
    """True when any roll, or a critical hit of that roll, drops the lead."""
    for damage, _count in hits:
        if damage >= my_hp or damage * 2 >= my_hp:
            return True
    return False


def _koga_win_fraction(player_hp, player_spe, player_hits, foes, pp, stock):
    """Roll race plus one Super Potion or Potion under the 35% KO rule.

    The item replaces the attack, spends no PP, and the foe still moves.
    Full Heal and Antidote are live cures. This rate does not invent a
    Sludge poison proc the source move table does not carry.
    """
    supers = int(stock.get("superPotion", 0) or 0)
    potions = int(stock.get("potion", 0) or 0)

    @lru_cache(maxsize=None)
    def prob(index, foe_hp, my_hp, turn, swings, supers_left, potions_left):
        if my_hp <= 0 or swings >= pp:
            return 0.0
        if index >= len(foes):
            return 1.0
        if turn == 0:
            if (not lead_ready(my_hp, player_hp, BATTLE_POTION_PERCENT)
                    and _hit_could_ko(my_hp, foes[index]["hits"])
                    and (supers_left > 0 or potions_left > 0)):
                if supers_left > 0:
                    healed = min(player_hp, my_hp + SUPER_POTION_HEAL)
                    return prob(index, foe_hp, healed, 1, swings, supers_left - 1, potions_left)
                healed = min(player_hp, my_hp + POTION_HEAL)
                return prob(index, foe_hp, healed, 1, swings, supers_left, potions_left - 1)
            total = 0.0
            for damage, count in player_hits[index]:
                left = foe_hp - damage
                if left <= 0:
                    if index + 1 >= len(foes):
                        total += count
                    else:
                        nxt = 0 if player_spe > foes[index + 1]["spe"] else 1
                        total += count * prob(
                            index + 1, foes[index + 1]["hp"], my_hp, nxt, swings + 1,
                            supers_left, potions_left)
                else:
                    total += count * prob(index, left, my_hp, 1, swings + 1, supers_left, potions_left)
            return total / 16
        total = 0.0
        for damage, count in foes[index]["hits"]:
            left = my_hp - damage
            if left > 0:
                total += count * prob(index, foe_hp, left, 0, swings, supers_left, potions_left)
        return total / 16

    first = 0 if player_spe > foes[0]["spe"] else 1
    return prob(0, foes[0]["hp"], player_hp, first, 0, supers, potions)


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
# Vermilion overlay. Misty's SPECIES_BASES and GYM_BASES stay the gym keys.
SURGE_BASES = {
    "pikachu": {"hp": 35, "atk": 55, "def": 30, "spa": 50, "spd": 40, "spe": 90},
    "raichu": {"hp": 60, "atk": 90, "def": 55, "spa": 90, "spd": 80, "spe": 100},
    "voltorb": {"hp": 40, "atk": 30, "def": 50, "spa": 55, "spd": 55, "spe": 100},
    "magnemite": {"hp": 25, "atk": 35, "def": 70, "spa": 95, "spd": 55, "spe": 45},
    "diglett": {"hp": 10, "atk": 55, "def": 25, "spa": 35, "spd": 45, "spe": 95},
    "dugtrio": {"hp": 35, "atk": 80, "def": 50, "spa": 50, "spd": 70, "spe": 120},
}
# Celadon overlay. Misty and Surge rows stay in their own tables.
ERIKA_BASES = {
    "oddish": {"hp": 45, "atk": 50, "def": 55, "spa": 75, "spd": 65, "spe": 30},
    "gloom": {"hp": 60, "atk": 65, "def": 70, "spa": 85, "spd": 75, "spe": 40},
    "vileplume": {"hp": 75, "atk": 80, "def": 85, "spa": 100, "spd": 90, "spe": 50},
    "victreebel": {"hp": 80, "atk": 105, "def": 65, "spa": 100, "spd": 60, "spe": 70},
    "tangela": {"hp": 65, "atk": 55, "def": 115, "spa": 100, "spd": 40, "spe": 60},
    "bulbasaur": {"hp": 45, "atk": 49, "def": 49, "spa": 65, "spd": 65, "spe": 45},
    "ivysaur": {"hp": 60, "atk": 62, "def": 63, "spa": 80, "spd": 80, "spe": 60},
    "exeggcute": {"hp": 60, "atk": 40, "def": 80, "spa": 60, "spd": 45, "spe": 40},
    # Route 10 counter for the tunnel grass wall. Not an Erika candidate.
    "spearow": {"hp": 40, "atk": 60, "def": 30, "spa": 31, "spd": 31, "spe": 70},
    "fearow": {"hp": 65, "atk": 90, "def": 65, "spa": 61, "spd": 61, "spe": 100},
}
SPECIES_TYPES = {
    "bellsprout": ("grass", "poison"), "weepinbell": ("grass", "poison"),
    "wartortle": ("water",), "blastoise": ("water",),
    "rattata": ("normal",), "raticate": ("normal",),
    "goldeen": ("water",), "horsea": ("water",), "shellder": ("water",),
    "staryu": ("water",), "starmie": ("water", "psychic"),
    "pikachu": ("electric",), "raichu": ("electric",), "voltorb": ("electric",),
    "magnemite": ("electric", "steel"),
    "diglett": ("ground",), "dugtrio": ("ground",),
    "oddish": ("grass", "poison"), "gloom": ("grass", "poison"),
    "vileplume": ("grass", "poison"), "victreebel": ("grass", "poison"),
    "tangela": ("grass",),
    "bulbasaur": ("grass", "poison"), "ivysaur": ("grass", "poison"),
    "exeggcute": ("grass", "psychic"),
    "spearow": ("normal", "flying"), "fearow": ("normal", "flying"),
    "koffing": ("poison",), "weezing": ("poison",), "muk": ("poison",), "arbok": ("poison",),
    "sandslash": ("ground",),
    "kadabra": ("psychic",), "drowzee": ("psychic",), "hypno": ("psychic",),
}
SPECIES_FAMILY = {
    "bellsprout": ("bellsprout", "weepinbell", "victreebel"),
    "weepinbell": ("weepinbell", "victreebel"),
    "wartortle": ("wartortle", "blastoise"),
    "blastoise": ("blastoise",),
    "rattata": ("rattata", "raticate"),
    "raticate": ("raticate",),
    "diglett": ("diglett", "dugtrio"),
    "dugtrio": ("dugtrio",),
    "spearow": ("spearow", "fearow"),
    "fearow": ("fearow",),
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
    "surf": {"type": "water", "category": "special", "power": 95, "accuracy": 100, "pp": 15},
    "strength": {"type": "normal", "category": "physical", "power": 80, "accuracy": 100, "pp": 15},
    "bubbleBeam": {"type": "water", "category": "special", "power": 65, "accuracy": 100, "pp": 20},
    "vineWhip": {"type": "grass", "category": "physical", "power": 35, "accuracy": 100, "pp": 15},
    "wrap": {"type": "normal", "category": "physical", "power": 15, "accuracy": 90, "pp": 20},
    "peck": {"type": "flying", "category": "physical", "power": 35, "accuracy": 100, "pp": 35},
    "quickAttack": {"type": "normal", "category": "physical", "power": 40, "accuracy": 100, "pp": 30},
    "tailWhip": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "pp": 30},
    "growth": {"type": "normal", "category": "status", "power": 0, "accuracy": 0, "pp": 40},
    "supersonic": {"type": "normal", "category": "status", "power": 0, "accuracy": 55, "pp": 20},
    "withdraw": {"type": "water", "category": "status", "power": 0, "accuracy": 0, "pp": 40},
    "scratch": {"type": "normal", "category": "physical", "power": 40, "accuracy": 100, "pp": 35},
    "cut": {"type": "normal", "category": "physical", "power": 50, "accuracy": 95, "pp": 30},
    "dig": {"type": "ground", "category": "physical", "power": 80, "accuracy": 100, "pp": 10},
    "slash": {"type": "normal", "category": "physical", "power": 70, "accuracy": 100, "pp": 20},
    "earthquake": {"type": "ground", "category": "physical", "power": 100, "accuracy": 100, "pp": 10},
    "thunderShock": {"type": "electric", "category": "special", "power": 40, "accuracy": 100, "pp": 30},
    "thunderbolt": {"type": "electric", "category": "special", "power": 95, "accuracy": 100, "pp": 15},
    "sonicBoom": {"type": "normal", "category": "special", "power": 0, "accuracy": 90, "pp": 20},
    "growl": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "pp": 40},
    "screech": {"type": "normal", "category": "status", "power": 0, "accuracy": 85, "pp": 40},
    "thunderWave": {"type": "electric", "category": "status", "power": 0, "accuracy": 100, "pp": 20},
    "sandAttack": {"type": "ground", "category": "status", "power": 0, "accuracy": 100, "pp": 15},
    "iceBeam": {"type": "ice", "category": "special", "power": 95, "accuracy": 100, "pp": 10},
    "absorb": {"type": "grass", "category": "special", "power": 20, "accuracy": 100, "pp": 25},
    "megaDrain": {"type": "grass", "category": "special", "power": 40, "accuracy": 100, "pp": 15},
    "razorLeaf": {"type": "grass", "category": "physical", "power": 55, "accuracy": 95, "pp": 25},
    "petalDance": {"type": "grass", "category": "special", "power": 120, "accuracy": 100, "pp": 10},
    "constrict": {"type": "normal", "category": "physical", "power": 10, "accuracy": 100, "pp": 35},
    "bind": {"type": "normal", "category": "physical", "power": 15, "accuracy": 85, "pp": 20},
    "barrage": {"type": "normal", "category": "physical", "power": 15, "accuracy": 85, "pp": 20},
    "poisonPowder": {"type": "poison", "category": "status", "power": 0, "accuracy": 75, "pp": 35},
    "stunSpore": {"type": "grass", "category": "status", "power": 0, "accuracy": 75, "pp": 30},
    "sleepPowder": {"type": "grass", "category": "status", "power": 0, "accuracy": 75, "pp": 15},
    "leechSeed": {"type": "grass", "category": "status", "power": 0, "accuracy": 90, "pp": 10},
    "leer": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "pp": 30},
    "furyAttack": {"type": "normal", "category": "physical", "power": 15, "accuracy": 85, "pp": 20},
    "hypnosis": {"type": "psychic", "category": "status", "power": 0, "accuracy": 60, "pp": 20},
    "reflect": {"type": "psychic", "category": "status", "power": 0, "accuracy": 0, "pp": 20},
    "pound": {"type": "normal", "category": "physical", "power": 40, "accuracy": 100, "pp": 35},
    "disable": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "pp": 20},
    "headbutt": {"type": "normal", "category": "physical", "power": 70, "accuracy": 100, "pp": 15},
    "poisonSting": {"type": "poison", "category": "physical", "power": 15, "accuracy": 100, "pp": 35},
    "psybeam": {"type": "psychic", "category": "special", "power": 65, "accuracy": 100, "pp": 20},
    "confusion": {"type": "psychic", "category": "special", "power": 50, "accuracy": 100, "pp": 25},
    "psychic": {"type": "psychic", "category": "special", "power": 90, "accuracy": 100, "pp": 10},
    "teleport": {"type": "psychic", "category": "status", "power": 0, "accuracy": 0, "pp": 20},
    "recover": {"type": "normal", "category": "status", "power": 0, "accuracy": 0, "pp": 10},
    "minimize": {"type": "normal", "category": "status", "power": 0, "accuracy": 0, "pp": 20},
    "smokescreen": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "pp": 20},
    "smog": {"type": "poison", "category": "special", "power": 20, "accuracy": 70, "pp": 20},
    "sludge": {"type": "poison", "category": "special", "power": 65, "accuracy": 100, "pp": 20},
    "poisonGas": {"type": "poison", "category": "status", "power": 0, "accuracy": 80, "pp": 40},
    "selfDestruct": {"type": "normal", "category": "physical", "power": 200, "accuracy": 100, "pp": 5},
    "toxic": {"type": "poison", "category": "status", "power": 0, "accuracy": 90, "pp": 10},
    "glare": {"type": "normal", "category": "status", "power": 0, "accuracy": 90, "pp": 30},
}
# Pokered learnsets, not the B2W2 strings. writeThird puts Thunderbolt in
# Raichu's third slot (lone skip 2, party index 3). Voltorb learns Selfdestruct
# at 22, so the level-21 set is Tackle, Screech, and Sonic Boom. Magnemite
# learns Sonic Boom at 21, so the level-20 set is Tackle. Gentleman's first
# turn is Growl; the continuous rate uses the damaging move every turn.
SURGE_TRAINERS = (
    {"name": "gentleman", "layers": (1, 3), "foes": (
        {"species": "pikachu", "level": 23, "moves": ("thunderShock", "growl", "thunderWave", "quickAttack")},
    )},
    {"name": "rocker", "layers": (1, 3), "foes": (
        {"species": "voltorb", "level": 20, "moves": ("tackle", "screech", "sonicBoom")},
        {"species": "magnemite", "level": 20, "moves": ("tackle",)},
        {"species": "voltorb", "level": 20, "moves": ("tackle", "screech", "sonicBoom")},
    )},
    {"name": "sailor", "layers": (1, 3), "foes": (
        {"species": "pikachu", "level": 21, "moves": ("thunderShock", "growl", "thunderWave", "quickAttack")},
        {"species": "pikachu", "level": 21, "moves": ("thunderShock", "growl", "thunderWave", "quickAttack")},
    )},
    {"name": "surge", "layers": (1, 3), "foes": (
        {"species": "voltorb", "level": 21, "moves": ("tackle", "screech", "sonicBoom")},
        {"species": "pikachu", "level": 18, "moves": ("thunderShock", "growl", "thunderWave", "quickAttack")},
        {"species": "raichu", "level": 24, "moves": ("thunderShock", "growl", "thunderbolt")},
    )},
)
# Pokered learnsets. Erika is layers 1 and 3. writeThird puts Mega Drain in
# Vileplume's third slot (gym leader 4, lone skip 2, party index 3). The other
# gym trainers are not leaders, so they keep movesAtLevel. Razor Leaf is
# accuracy 95 and critStage 1. Bind and Barrage are accuracy 85. Barrage's
# 2–5 hits are scored as one hit of power 15. The Erika path assumes those
# hits land and does not roll a crit.
ERIKA_TRAINERS = (
    {"name": "lass", "layers": (1,), "foes": (
        {"species": "bellsprout", "level": 23, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
        {"species": "weepinbell", "level": 23, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
    )},
    {"name": "beauty", "layers": (1, 3), "foes": (
        {"species": "oddish", "level": 21, "moves": ("absorb", "poisonPowder", "stunSpore", "sleepPowder")},
        {"species": "bellsprout", "level": 21, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
        {"species": "oddish", "level": 21, "moves": ("absorb", "poisonPowder", "stunSpore", "sleepPowder")},
        {"species": "bellsprout", "level": 21, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
    )},
    {"name": "jr", "layers": (1,), "foes": (
        {"species": "bulbasaur", "level": 24, "moves": ("growl", "leechSeed", "vineWhip", "poisonPowder")},
        {"species": "ivysaur", "level": 24, "moves": ("growl", "leechSeed", "vineWhip", "poisonPowder")},
    )},
    {"name": "beauty-2", "layers": (1, 3), "foes": (
        {"species": "bellsprout", "level": 24, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
        {"species": "bellsprout", "level": 24, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
    )},
    {"name": "lass-2", "layers": (1,), "foes": (
        {"species": "oddish", "level": 23, "moves": ("absorb", "poisonPowder", "stunSpore", "sleepPowder")},
        {"species": "gloom", "level": 23, "moves": ("absorb", "poisonPowder", "stunSpore", "sleepPowder")},
    )},
    {"name": "beauty-3", "layers": (1, 3), "foes": (
        {"species": "exeggcute", "level": 26, "moves": ("barrage", "hypnosis", "reflect")},
    )},
    {"name": "cooltrainer", "layers": (1, 3), "foes": (
        {"species": "weepinbell", "level": 24, "moves": ("wrap", "poisonPowder", "sleepPowder", "stunSpore")},
        {"species": "gloom", "level": 24, "moves": ("absorb", "poisonPowder", "stunSpore", "sleepPowder")},
        {"species": "ivysaur", "level": 24, "moves": ("growl", "leechSeed", "vineWhip", "poisonPowder")},
    )},
    {"name": "erika", "layers": (1, 3), "foes": (
        {"species": "victreebel", "level": 29, "moves": ("razorLeaf", "wrap", "poisonPowder", "sleepPowder")},
        {"species": "tangela", "level": 24, "moves": ("constrict", "bind")},
        {"species": "vileplume", "level": 29, "moves": ("petalDance", "poisonPowder", "megaDrain", "sleepPowder")},
    )},
)
# Fuchsia overlay. Set only while party_koga_plan runs, then cleared.
KOGA_BASES = {
    "koffing": {"hp": 40, "atk": 65, "def": 95, "spa": 60, "spd": 45, "spe": 35},
    "weezing": {"hp": 65, "atk": 90, "def": 120, "spa": 85, "spd": 70, "spe": 60},
    "muk": {"hp": 105, "atk": 105, "def": 75, "spa": 65, "spd": 100, "spe": 50},
    "arbok": {"hp": 60, "atk": 85, "def": 69, "spa": 65, "spd": 79, "spe": 80},
    "sandslash": {"hp": 75, "atk": 100, "def": 110, "spa": 45, "spd": 55, "spe": 65},
    "kadabra": {"hp": 40, "atk": 35, "def": 30, "spa": 120, "spd": 70, "spe": 105},
    "drowzee": {"hp": 60, "atk": 48, "def": 45, "spa": 43, "spd": 90, "spe": 42},
    "hypno": {"hp": 85, "atk": 73, "def": 70, "spa": 73, "spd": 115, "spe": 67},
}
# Pokered learnsets. Koga is layers 1 and 3. writeThird puts Toxic in Weezing's
# third slot (gym leader 5, lone skip 3, party index 4). Jugglers and Tamers
# are layer 1. Selfdestruct is scored as a repeatable 200-power hit. Misty
# stays on the no-potion fraction. Only this gym may spend the KO potion.
KOGA_TRAINERS = (
    {"name": "juggler", "layers": (1,), "foes": (
        {"species": "hypno", "level": 38, "moves": ("confusion", "headbutt", "poisonGas", "psychic")},
    )},
    {"name": "juggler-2", "layers": (1,), "foes": (
        {"species": "drowzee", "level": 31, "moves": ("disable", "confusion", "headbutt", "poisonGas")},
        {"species": "drowzee", "level": 31, "moves": ("disable", "confusion", "headbutt", "poisonGas")},
        {"species": "kadabra", "level": 31, "moves": ("confusion", "disable", "psybeam", "recover")},
        {"species": "drowzee", "level": 31, "moves": ("disable", "confusion", "headbutt", "poisonGas")},
    )},
    {"name": "juggler-3", "layers": (1,), "foes": (
        {"species": "drowzee", "level": 34, "moves": ("confusion", "headbutt", "poisonGas", "psychic")},
        {"species": "kadabra", "level": 34, "moves": ("confusion", "disable", "psybeam", "recover")},
    )},
    {"name": "tamer", "layers": (1,), "foes": (
        {"species": "sandslash", "level": 34, "moves": ("scratch", "sandAttack", "slash", "poisonSting")},
        {"species": "arbok", "level": 34, "moves": ("leer", "poisonSting", "bite", "glare")},
    )},
    {"name": "tamer-2", "layers": (1,), "foes": (
        {"species": "arbok", "level": 33, "moves": ("leer", "poisonSting", "bite", "glare")},
        {"species": "sandslash", "level": 33, "moves": ("scratch", "sandAttack", "slash", "poisonSting")},
        {"species": "arbok", "level": 33, "moves": ("leer", "poisonSting", "bite", "glare")},
    )},
    {"name": "juggler-4", "layers": (1,), "foes": (
        {"species": "drowzee", "level": 34, "moves": ("confusion", "headbutt", "poisonGas", "psychic")},
        {"species": "hypno", "level": 34, "moves": ("disable", "confusion", "headbutt", "poisonGas")},
    )},
    {"name": "koga", "layers": (1, 3), "foes": (
        {"species": "koffing", "level": 37, "moves": ("tackle", "smog", "sludge", "smokescreen")},
        {"species": "muk", "level": 39, "moves": ("disable", "poisonGas", "minimize", "sludge")},
        {"species": "koffing", "level": 37, "moves": ("tackle", "smog", "sludge", "smokescreen")},
        {"species": "weezing", "level": 43, "moves": ("smog", "sludge", "toxic", "selfDestruct")},
    )},
)
KOGA_ITEM_STOCK = {"superPotion": 10, "potion": 0, "fullHeal": 5, "antidote": 10}
KOGA_NOTES = {
    "potions": True,
    "healing": "super potion or potion under 35% when the next hit could KO; full heal or antidote on poison or toxic",
    "centers": "full HP and PP before each gym trainer",
    "level_cap": "max(current level + 8, 50)",
    "accuracy": "a move under accuracy 100 is scored as a hit",
    "selfdestruct": "scored as a repeatable 200-power hit",
    "status_proc": "no sludge poison proc in the source move table; the rate uses the chosen damaging move",
}
_KOGA_PLAN_CACHE = {}
_BASE_OVERLAY = {}
HM_SLOTS = ("cut", "fly", "surf", "strength", "flash")
SQUIRTLE_LINE = ("squirtle", "wartortle", "blastoise")


def tunnel_voltorb_cover(party, active):
    """Index of the Water mon that should take a Route 10 Voltorb, or None.

    Running fails while Voltorb is faster. Electric is 2x into the Flying
    grind lead, and the failed escape faints Spearow before the battle ends.
    """
    if type(active) is not int or not 1 <= active <= len(party):
        return None
    if party[active - 1].get("species") not in SPECIES_FAMILY["spearow"]:
        return None
    for index, mon in enumerate(party, 1):
        if mon.get("species") in SQUIRTLE_LINE and mon.get("hp", 0) > 0:
            return index
    return None
ERIKA_NOTES = {
    "potions": False,
    "accuracy": "a move under accuracy 100 is scored as a hit",
    "crit": "razorLeaf critStage 1 is not a crit",
    "barrage": "scored as one hit of power 15, not 2-5",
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
    bases = (_BASE_OVERLAY.get(species) or SPECIES_BASES.get(species) or GYM_BASES.get(species)
             or SURGE_BASES.get(species) or ERIKA_BASES.get(species))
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
    if species == "diglett" and level >= 26:
        return "dugtrio"
    if species == "spearow" and level >= 20:
        return "fearow"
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


def _trainer_outcome(mon, level, trainer, assume_hit=False, stock=None):
    """One full-HP trainer. Foes carry no HP between trainers.

    assume_hit scores a move under accuracy 100 as a hit across the 85–100
    roll. Surge and Misty still require accuracy 100. stock is the Koga bag.
    A trainer already at 90% without an item keeps that rate, so the bag is
    not spent. A shorter race may spend a Super Potion or a Potion under the
    35% KO rule. Source moves are recorded only on that Koga path.
    """
    ivs, evs, nature, moves = _member_build(mon)
    projected = _battle_species(mon["species"], level)
    ours = calc_stats(_species_bases(projected), level, ivs, evs, nature)
    our_types = SPECIES_TYPES[projected]
    shown = None
    packed = []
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
            pinfo = _move_info(player_key) if assume_hit else _require_accurate(player_key)
            finfo = _move_info(foe_key) if assume_hit else _require_accurate(foe_key)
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
                row = {
                    "species": foe["species"], "level": foe["level"], "hp": stats["maxHP"],
                    "player_move": player_key, "chosen_move": foe_key,
                    "player_damage": [player_weights[0][0], player_weights[-1][0]],
                    "foe_damage": [foe_weights[0][0], foe_weights[-1][0]],
                }
                if assume_hit:
                    row["player_accuracy"] = pinfo["accuracy"]
                    row["foe_accuracy"] = finfo["accuracy"]
                    row["assumes_hit"] = True
                if stock is not None:
                    row["moves"] = list(foe["moves"])
                rows.append(row)
        packed.append((ours["maxHP"], ours["spe"], tuple(player_hits), tuple(foes), min(pps)))
        if foe_nature == 0:
            shown = rows
    bare = [
        _win_fraction(hp, spe, hits, foes, pp)
        for hp, spe, hits, foes, pp in packed
    ]
    use_items = stock is not None and min(bare) < 0.9
    rates = {}
    for index, foe_nature in enumerate(MISTY_NATURES):
        hp, spe, hits, foes, pp = packed[index]
        if use_items:
            rates[NATURE_NAMES[foe_nature]] = _koga_win_fraction(hp, spe, hits, foes, pp, stock)
        else:
            rates[NATURE_NAMES[foe_nature]] = bare[index]
    result = {
        "name": trainer["name"], "minimum_rate": min(rates.values()),
        "rates": rates, "foes": shown,
    }
    if use_items:
        result["items"] = True
    return result


def _line_at(mon, level, battles=None, trainers=None, assume_hit=False, stock=None):
    if battles is None:
        roster = GYM_TRAINERS if trainers is None else trainers
        battles = [
            _trainer_outcome(mon, level, trainer, assume_hit=assume_hit, stock=stock)
            for trainer in roster
        ]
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


def _ground_moves(level):
    """Pokered Diglett moves. Dugtrio at 26 keeps that set, then Slash at 35."""
    learned = ["scratch"]
    for learned_level, move in ((15, "growl"), (19, "dig"), (24, "sandAttack")):
        if level >= learned_level:
            learned.append(move)
    if level >= 26:
        if level >= 35:
            learned.append("slash")
        if level >= 47:
            learned.append("earthquake")
    else:
        if level >= 31:
            learned.append("slash")
        if level >= 40:
            learned.append("earthquake")
    return learned[-4:]


def _neutral_individual():
    keys = ("hp", "atk", "def", "spa", "spd", "spe")
    return {"ivs": {key: 15 for key in keys}, "evs": {key: 0 for key in keys}}


def diglett_candidate(level=19):
    """A cave Diglett that already knows Dig. Neutral 15 IVs, no EVs.

    The live catch replaces this template with the real IVs before any grind.
    """
    if type(level) is not int or level < 19 or level > 40:
        raise ProtocolError("Diglett candidate needs a level that knows Dig")
    return {
        "species": "diglett", "level": level, "nature_id": 0,
        "moves": _ground_moves(level), "individuals": _neutral_individual(),
    }


def _surge_probe(mon, level):
    if mon.get("species") in ("diglett", "dugtrio"):
        return dict(mon, level=level, moves=_ground_moves(level))
    return mon


def _first_surge_level(mon):
    start = mon["level"]
    for level in range(start, 41):
        line = _line_at(_surge_probe(mon, level), level, trainers=SURGE_TRAINERS)
        if line["ready"]:
            return line
    return None


def party_surge_plan(party, candidate=None):
    """90% table for this party against the Vermilion Gym.

    Electric is 2x into Wartortle. No Potion stalling and no crits. A speed
    tie lets the foe move first. Quick Attack is priority 1, and this rate
    lets the faster mon move first instead. The published foe rows are the
    neutral nature. A Diglett candidate is only the catch plan: the real
    specimen is scored again after it is caught.
    """
    if not isinstance(party, list) or not party:
        raise ProtocolError("surge plan requires the party")
    lines = []
    for index, mon in enumerate(party, 1):
        line = _line_at(mon, mon["level"], trainers=SURGE_TRAINERS)
        line["party_index"] = index
        line["gap"] = 0 if line["ready"] else None
        lines.append(line)
    ready = [line for line in lines if line["ready"]]
    notes = {
        "potions": False,
        "priority": "quickAttack is priority 1; the rate lets the faster mon move first",
        "gentleman": "the first turn is Growl; the rate uses the damaging move every turn",
        "raichu": "slot 3 is Thunderbolt",
    }
    if ready:
        chosen = max(ready, key=lambda line: (line["minimum_rate"], -line["party_index"]))
        return {
            "ready": True, "lead": chosen["species"], "level": chosen["level"],
            "minimum_rate": chosen["minimum_rate"], "lines": lines, **notes,
        }
    best = None
    for index, mon in enumerate(party, 1):
        found = _first_surge_level(mon)
        if found is None or found["level"] <= mon["level"]:
            continue
        gap = found["level"] - mon["level"]
        rank = (gap, found["level"], index)
        if best is None or rank < best[0]:
            best = (rank, mon["species"], found["level"], found["minimum_rate"], False)
    caught = None
    if candidate is not None:
        if not isinstance(candidate, dict) or candidate.get("species") not in ("diglett", "dugtrio"):
            raise ProtocolError("surge candidate must be a Diglett")
        caught = _first_surge_level(candidate)
        if caught is not None:
            gap = caught["level"] - candidate["level"]
            rank = (gap, caught["level"], len(party) + 1)
            if best is None or rank < best[0]:
                best = (rank, candidate["species"], caught["level"], caught["minimum_rate"], True)
    if best is None:
        raise ProtocolError(
            "no party line through level 40 wins 90% of the Vermilion Gym without a Potion")
    _, species, level, rate, catch = best
    plan = {
        "ready": False, "lead": species, "level": level, "minimum_rate": rate,
        "grind_species": species, "grind_level": level, "lines": lines, **notes,
    }
    if catch:
        plan["catch"] = "diglett"
    if caught is not None:
        plan["candidate_level"] = caught["level"]
        plan["candidate_rate"] = caught["minimum_rate"]
    return plan


def _erika_taught(mon, level):
    """Ice Beam over the first non-HM on the Squirtle line. Other species stay."""
    moves = list(mon.get("moves") or [])
    if mon.get("species") not in SQUIRTLE_LINE or "iceBeam" in moves:
        return None
    slot = next((index for index, key in enumerate(moves) if key not in HM_SLOTS), None)
    if slot is None:
        return None
    replaced = moves[slot]
    moves[slot] = "iceBeam"
    return dict(mon, level=level, moves=moves), replaced


def _first_erika_level(mon, max_gap=None):
    """Smallest level at or above the current one that clears Erika's gym.

    The Squirtle line is also scored with Ice Beam in the first non-HM slot.
    A ready current moveset wins over a teach at the same level. max_gap stops
    the search once another line already wins with a shorter climb.
    """
    start = mon["level"]
    best = None
    for level in range(start, 41):
        gap = level - start
        if max_gap is not None and gap > max_gap:
            break
        if best is not None and gap > best[0][0]:
            break
        probes = [(dict(mon, level=level), None)]
        taught = _erika_taught(mon, level)
        if taught is not None:
            probes.append(taught)
        for probe, replaced in probes:
            if level == start and replaced is None:
                continue
            penalty = 0 if replaced is None else 1
            if best is not None and (gap, penalty) > best[0][:2]:
                continue
            line = _line_at(probe, level, trainers=ERIKA_TRAINERS, assume_hit=True)
            if not line["ready"]:
                continue
            rank = (gap, penalty, -line["minimum_rate"])
            if best is None or rank < best[0]:
                best = (rank, level, line, replaced)
        if best is not None and best[1] == level and best[0][1] == 0:
            break
    return best


def party_erika_plan(party):
    """90% table for this party against Erika and the gym trainers on her path.

    Grass is 2x into Wartortle and resists Diglett. No Potion stalling and no
    crits. A speed tie lets the foe move first. Moves under accuracy 100 are
    scored as hits. Barrage is one hit of power 15. No catch unless Ice Beam
    on the Squirtle line never reaches 90% by level 40.
    """
    if not isinstance(party, list) or not party:
        raise ProtocolError("erika plan requires the party")
    lines = []
    for index, mon in enumerate(party, 1):
        # The Route 10 bird is only the tunnel grass wall. Erika still grinds
        # the Squirtle line, and the gym fight puts that line back in front.
        if mon.get("species") in SPECIES_FAMILY["spearow"]:
            continue
        line = _line_at(mon, mon["level"], trainers=ERIKA_TRAINERS, assume_hit=True)
        line["party_index"] = index
        lines.append(line)
    ready = [line for line in lines if line["ready"]]
    if ready:
        chosen = max(ready, key=lambda line: (line["minimum_rate"], -line["party_index"]))
        return {
            "ready": True, "lead": chosen["species"], "level": chosen["level"],
            "minimum_rate": chosen["minimum_rate"], "lines": lines,
            "battles": chosen["battles"], **ERIKA_NOTES,
        }
    best = None
    order = sorted(
        range(len(party)),
        key=lambda index: 0 if party[index].get("species") in SQUIRTLE_LINE else 1)
    for index in order:
        mon = party[index]
        if mon.get("species") in SPECIES_FAMILY["spearow"]:
            continue
        found = _first_erika_level(mon, None if best is None else best[0][0])
        if found is None:
            continue
        rank, level, line, replaced = found
        gap, penalty, _rate_key = rank
        full = (gap, penalty, index)
        if best is not None and full >= best[0]:
            continue
        best = (full, mon["species"], level, line["minimum_rate"], replaced, line["battles"])
    if best is None:
        raise ProtocolError(
            "no party line through level 40 wins 90% of Erika's gym without a Potion")
    _, species, level, rate, replaced, battles = best
    plan = {
        "ready": False, "lead": species, "level": level, "minimum_rate": rate,
        "grind_species": species, "grind_level": level, "lines": lines,
        "battles": battles, **ERIKA_NOTES,
    }
    if replaced is not None:
        plan["teach"] = "iceBeam"
        plan["replace"] = replaced
    return plan


def koga_level_cap(level):
    """Highest level this Koga search may grind. A level-42 lead searches to 50."""
    if type(level) is not int or level < 1:
        raise ProtocolError("koga level cap requires a party level")
    return max(level + 8, 50)


def _first_koga_level(mon, stock=None, ceiling=None):
    """Smallest level at or above the current one that clears Koga's gym."""
    start = mon["level"]
    if type(start) is not int:
        raise ProtocolError("koga plan member is missing a level")
    if stock is None:
        stock = KOGA_ITEM_STOCK
    cap = koga_level_cap(start)
    if ceiling is not None:
        cap = min(cap, ceiling)
    for level in range(start, cap + 1):
        line = _line_at(mon, level, trainers=KOGA_TRAINERS, assume_hit=True, stock=stock)
        if line["ready"]:
            return line
    return None


def _koga_plan_signature(party, stock):
    return (
        tuple(
            (mon.get("species"), mon.get("level"), tuple(mon.get("moves") or ()), mon.get("nature_id"))
            for mon in party
        ),
        tuple(sorted((key, int(stock.get(key, 0) or 0)) for key in ("superPotion", "potion"))),
    )


def party_koga_plan(party, stock=None):
    """90% table for this party against Koga and every Fuchsia gym trainer.

    Each battle starts from the full HP and PP a Fuchsia Center visit leaves.
    The live call is after Surf and Strength are taught. Current moves only.
    A Super Potion or Potion is legal under 35% when the next hit could KO.
    No crits in the damage roll. A speed tie lets the foe move first. Moves
    under accuracy 100 are scored as hits. Selfdestruct is one 200-power hit
    with no faint rule. The search cap is max(current level + 8, 50). Every
    party line is scored, including Spearow.
    """
    if not isinstance(party, list) or not party:
        raise ProtocolError("koga plan requires the party")
    if stock is None:
        stock = KOGA_ITEM_STOCK
    signature = _koga_plan_signature(party, stock)
    cached = _KOGA_PLAN_CACHE.get(signature)
    if cached is not None:
        return cached
    previous = dict(_BASE_OVERLAY)
    _BASE_OVERLAY.clear()
    _BASE_OVERLAY.update(KOGA_BASES)
    try:
        lines = []
        for index, mon in enumerate(party, 1):
            line = _line_at(mon, mon["level"], trainers=KOGA_TRAINERS, assume_hit=True, stock=stock)
            line["party_index"] = index
            lines.append(line)
        ready = [line for line in lines if line["ready"]]
        if ready:
            chosen = max(ready, key=lambda line: (line["minimum_rate"], -line["party_index"]))
            plan = {
                "ready": True, "lead": chosen["species"], "level": chosen["level"],
                "minimum_rate": chosen["minimum_rate"], "lines": lines,
                "battles": chosen["battles"], **KOGA_NOTES,
            }
            _KOGA_PLAN_CACHE[signature] = plan
            return plan
        best = None
        order = sorted(
            range(len(party)),
            key=lambda index: (0 if party[index].get("species") in SQUIRTLE_LINE else 1, index))
        for index in order:
            mon = party[index]
            ceiling = None
            if best is not None:
                if type(mon.get("level")) is not int:
                    continue
                ceiling = mon["level"] + best[0][0]
                if ceiling < mon["level"]:
                    continue
            found = _first_koga_level(mon, stock, ceiling)
            if found is None or found["level"] <= mon["level"]:
                continue
            gap = found["level"] - mon["level"]
            rank = (gap, found["level"], index + 1)
            if best is None or rank < best[0]:
                best = (rank, mon["species"], found["level"], found["minimum_rate"], found["battles"])
        if best is None:
            raise ProtocolError(
                "no party line within its level cap wins 90% of Koga's gym")
        _, species, level, rate, battles = best
        plan = {
            "ready": False, "lead": species, "level": level, "minimum_rate": rate,
            "grind_species": species, "grind_level": level, "lines": lines,
            "battles": battles, **KOGA_NOTES,
        }
        _KOGA_PLAN_CACHE[signature] = plan
        return plan
    finally:
        _BASE_OVERLAY.clear()
        _BASE_OVERLAY.update(previous)


# Measured 76ad733e process 0003 snapshots, not neutral trainer IVs.
# Oddish def 32 / Bulbasaur def 33. A neutral Bulbasaur would be easier.
TUNNEL_GRASS_FOES = (
    {"species": "oddish", "level": 22, "hp": 55, "atk": 30, "def": 32, "spa": 36, "spd": 40, "spe": 21,
     "moves": ("absorb", "poisonPowder", "stunSpore", "sleepPowder")},
    {"species": "bulbasaur", "level": 22, "hp": 55, "atk": 30, "def": 33, "spa": 33, "spd": 37, "spe": 28,
     "moves": ("growl", "leechSeed", "vineWhip", "poisonPowder")},
)
TUNNEL_ATTACK_CAP = 8
TUNNEL_ROLL = 85
_STAGE_NUM = (2, 2, 2, 2, 2, 2, 2, 3, 4, 5, 6, 7, 8)
_STAGE_DEN = (8, 7, 6, 5, 4, 3, 2, 2, 2, 2, 2, 2, 2)


def _stage_stat(stat, stage):
    stage = max(-6, min(6, stage))
    return math.floor(stat * _STAGE_NUM[stage + 6] / _STAGE_DEN[stage + 6])


def _tunnel_one(player, foe):
    """One foe, roll 85 both sides. Growl twice, then Leech Seed, then damage.

    Powders are not hits. Leech ticks at the end of the round it lands.
    Absorb heals half the damage. More than 8 pecks, or a faint, is not a
    short fight.
    """
    hp = foe["hp"]
    mine = player["maxHP"]
    stage = 0
    growls = 2 if "growl" in foe["moves"] else 0
    seed_left = "leechSeed" in foe["moves"]
    seeded = False
    attacks = 0
    player_first = player["spe"] > foe["spe"]
    damaging = "vineWhip" if "vineWhip" in foe["moves"] else "absorb"

    def peck():
        nonlocal hp, attacks
        attacks += 1
        atk = _stage_stat(player["atk"], stage)
        hp -= gen5_damage(player["level"], 35, atk, foe["def"], TUNNEL_ROLL, True, 2.0)

    def foe_act():
        nonlocal stage, growls, seed_left, seeded, mine, hp
        if growls:
            stage = max(-6, stage - 1)
            growls -= 1
            return
        if seed_left:
            seed_left = False
            seeded = True
            return
        info = GYM_MOVES[damaging]
        if info["category"] == "physical":
            attack, defense = foe["atk"], player["def"]
        else:
            attack, defense = foe["spa"], player["spd"]
        effect = type_matchup(info["type"], ("normal", "flying"))
        damage = gen5_damage(foe["level"], info["power"], attack, defense, TUNNEL_ROLL, True, effect)
        mine -= damage
        if damaging == "absorb" and damage > 0:
            hp = min(foe["hp"], hp + damage // 2)

    def tick():
        nonlocal mine, hp
        if not seeded or mine <= 0 or hp <= 0:
            return
        sap = max(1, player["maxHP"] // 8)
        mine -= sap
        hp = min(foe["hp"], hp + sap)

    for _ in range(TUNNEL_ATTACK_CAP + 1):
        for action in ((peck, foe_act) if player_first else (foe_act, peck)):
            if hp <= 0 or mine <= 0:
                break
            action()
            if attacks > TUNNEL_ATTACK_CAP:
                return {"ko": False, "attacks": attacks, "hp_left": max(0, mine)}
        if hp <= 0:
            return {"ko": True, "attacks": attacks, "hp_left": mine}
        tick()
        if mine <= 0:
            return {"ko": False, "attacks": attacks, "hp_left": 0}
    return {"ko": False, "attacks": attacks, "hp_left": max(0, mine)}


def party_tunnel_grass_plan(party):
    """Short peck race against the measured Rock Tunnel grass wall.

    A wild Spearow loses to Vine Whip plus Leech Seed. Fearow at the level-20
    evolution clears both foes in three low rolls. Status is not assumed to land.
    The caught specimen is scored from its own IVs. No bird means catch one.
    """
    if not isinstance(party, list) or not party:
        raise ProtocolError("tunnel grass plan requires the party")
    family = SPECIES_FAMILY["spearow"]
    birds = [mon for mon in party if mon.get("species") in family]
    if len(birds) > 1:
        raise ProtocolError("tunnel grass plan found more than one Spearow")
    if not birds:
        return {
            "ready": False, "lead": None, "catch": "spearow", "attacks": None,
            "reason": "no flying counter", "foes": [],
        }
    mon = birds[0]
    ivs, evs, nature, moves = _member_build(mon)
    projected = _battle_species(mon["species"], mon["level"])
    stats = calc_stats(_species_bases(projected), mon["level"], ivs, evs, nature)
    base = {
        "ready": False, "lead": mon["species"], "projected": projected,
        "level": mon["level"], "catch": None, "move": "peck", "roll": TUNNEL_ROLL,
        "cap": TUNNEL_ATTACK_CAP, "stats": stats,
    }
    if "peck" not in moves:
        return dict(base, attacks=None, reason="no peck", foes=[])
    player = {
        "level": mon["level"], "maxHP": stats["maxHP"], "atk": stats["atk"],
        "def": stats["def"], "spd": stats["spd"], "spe": stats["spe"],
    }
    rows = []
    for foe in TUNNEL_GRASS_FOES:
        row = _tunnel_one(player, foe)
        row["species"] = foe["species"]
        rows.append(row)
    ready = all(row["ko"] and row["attacks"] <= TUNNEL_ATTACK_CAP for row in rows)
    return dict(
        base, ready=ready, attacks=[row["attacks"] for row in rows],
        hp_left=[row["hp_left"] for row in rows], foes=rows,
        reason=None if ready else "short fight",
    )


def celadon_mart_stock(text):
    """2F clerk stock and prices from items.lua. The table uses bracket keys."""
    if not isinstance(text, str) or "celadonMart2FClerk1Text" not in text:
        raise ProtocolError("Celadon Mart stock is missing from items.lua")
    prices = {}
    for name, price in re.findall(r'\n\s+(\w+) = \{[^}]*\["price"\] = (\d+)', text):
        prices[name] = int(price)
    listed = re.search(r'celadonMart2FClerk1Text = \{([^}]+)\}', text)
    if listed is None:
        raise ProtocolError("Celadon 2F clerk stock is missing from items.lua")
    stock = re.findall(r'"(\w+)"', listed.group(1))
    if not stock or any(item not in prices or prices[item] <= 0 for item in stock):
        raise ProtocolError("Celadon 2F clerk price is missing")
    return stock, {item: prices[item] for item in stock}


def mart_clerk_stock(text, key):
    """One clerk list and its prices from items.lua. The table uses bracket keys."""
    if not isinstance(text, str) or not isinstance(key, str) or key not in text:
        raise ProtocolError("mart stock is missing from items.lua: " + str(key))
    prices = {}
    for name, price in re.findall(r'\n\s+(\w+) = \{[^}]*\["price"\] = (\d+)', text):
        prices[name] = int(price)
    listed = re.search(re.escape(key) + r" = \{([^}]+)\}", text)
    if listed is None:
        raise ProtocolError("mart clerk stock is missing from items.lua: " + key)
    stock = re.findall(r'"(\w+)"', listed.group(1))
    if not stock or any(item not in prices or prices[item] <= 0 for item in stock):
        raise ProtocolError("mart clerk price is missing: " + key)
    return stock, {item: prices[item] for item in stock}


def flash_plan(quantity, owned, threshold):
    """HM05 is cheap only at the Route 2 aide's threshold. This route does not walk there.

    use_flash stays false: Rock Tunnel darkness is a palette offset, and a
    cheap aide still raises instead of leaving the east road.
    """
    if type(threshold) is not int or isinstance(threshold, bool) or threshold != 10:
        raise ProtocolError("HM05 aide threshold is not 10")
    if type(quantity) is not int or isinstance(quantity, bool) or quantity < 0:
        raise ProtocolError("HM05 quantity is not a count")
    if type(owned) is not int or isinstance(owned, bool) or owned < 0:
        raise ProtocolError("owned species count is not a count")
    cheap = quantity == 0 and owned >= threshold
    return {
        "cheap": cheap, "use_flash": False, "walk_route2": cheap,
        "threshold": threshold, "owned": owned, "quantity": quantity,
    }


def hm05_threshold(export):
    """The Vermilion export's Route 2 aide. The only accepted threshold is 10."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("item") == "hm05" and "threshold" in node:
                found.append(node["threshold"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(export)
    if found != [10]:
        raise ProtocolError("HM05 aide threshold is not 10: " + str(found))
    return 10


def anne_rival_row(definition, starter):
    """The Anne rival's team is the counter-starter, not the flat export row.

    The flat party is the Charmander-starter Wartortle line. A Squirtle save
    fights Ivysaur. battle() matches party and payout exactly.
    """
    parties = definition.get("rival_parties") if isinstance(definition, dict) else None
    selected = parties.get(starter) if isinstance(parties, dict) else None
    party = selected.get("party") if isinstance(selected, dict) else None
    payout = selected.get("payout") if isinstance(selected, dict) else None
    if not isinstance(party, list) or not party or type(payout) is not int:
        raise ProtocolError("Anne rival party missing for starter: " + str(starter))
    return dict(definition, party=copy.deepcopy(party), payout=payout)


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
    """Super Potion or Potion under 35% when the observed enemy hit could KO.

    `lastDamage` counts only while the enemy is the attacker. A critical hit
    of that same move is twice the observed damage. Poison or Toxic then takes
    a Full Heal, or an Antidote when no Full Heal is held. The KO heal wins
    when both apply. Misty does not call this.
    """
    if not isinstance(player, dict) or not isinstance(battle, dict):
        return None
    hp = player.get("hp")
    maximum = player.get("maxHP")
    if type(hp) is not int or type(maximum) is not int or maximum < 1 or hp <= 0:
        return None
    quantities = inventory.get("quantities") if isinstance(inventory, dict) else None
    if not isinstance(quantities, dict):
        return None
    threatened = False
    if not lead_ready(hp, maximum, BATTLE_POTION_PERCENT) and battle.get("attackerSide") == "enemy":
        damage = battle.get("lastDamage")
        if type(damage) is int and damage > 0 and (damage >= hp or damage * 2 >= hp):
            threatened = True
    if threatened:
        if quantities.get("superPotion", 0) > 0:
            return "superPotion"
        if quantities.get("potion", 0) > 0:
            return "potion"
    if player.get("status") in {"poison", "badPoison"}:
        if quantities.get("fullHeal", 0) > 0:
            return "fullHeal"
        if quantities.get("antidote", 0) > 0:
            return "antidote"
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
    if zone_id in VERMILION_SIDE:
        return "VermilionPokecenter"
    if zone_id in ROCK_TUNNEL_SIDE:
        return "RockTunnelPokecenter"
    if zone_id in LAVENDER_SIDE:
        return "LavenderPokecenter"
    if zone_id in CELADON_SIDE:
        return "CeladonPokecenter"
    if zone_id in HIDEOUT_SIDE:
        return "CeladonPokecenter"
    if zone_id in ROAD_SIDE:
        return "LavenderPokecenter"
    if zone_id in FUCHSIA_SIDE:
        return "FuchsiaPokecenter"
    raise ProtocolError("no Pokémon Center on this side of the route: " + str(zone_id))


def east_zone_overlap():
    """Map ids claimed by two Centers. Empty when the east roads are disjoint."""
    sides = (MOON_SIDE, CERULEAN_SIDE, VERMILION_SIDE, ROCK_TUNNEL_SIDE, LAVENDER_SIDE,
             CELADON_SIDE, HIDEOUT_SIDE, ROAD_SIDE, FUCHSIA_SIDE)
    overlap = set()
    for index, left in enumerate(sides):
        for right in sides[index + 1:]:
            overlap.update(left & right)
    return overlap


def east_trainer_row(trainer_id, digest, raw, manifest_digest):
    """One content-cache trainer. The chunk has no schema, so the hash is the check."""
    if not isinstance(trainer_id, str) or ":objects:" not in trainer_id:
        raise ProtocolError("east trainer id is not an object: " + str(trainer_id))
    if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ProtocolError("east trainer digest is not a hash: " + trainer_id)
    if not isinstance(raw, (bytes, bytearray)):
        raise ProtocolError("east trainer chunk is not bytes: " + trainer_id)
    actual = hashlib.sha256(raw).hexdigest()
    if actual != digest or manifest_digest != digest:
        raise ProtocolError("east trainer chunk hash differs: " + trainer_id)
    row = json.loads(raw)
    party = row.get("party") if isinstance(row, dict) else None
    payout = row.get("payout") if isinstance(row, dict) else None
    if (row.get("id") != trainer_id or row.get("map_id") != trainer_id.rsplit(":objects:", 1)[0]
            or not isinstance(party, list) or not party
            or type(payout) is not int or isinstance(payout, bool)):
        raise ProtocolError("east trainer row is not a party: " + trainer_id)
    for mon in party:
        level = mon.get("level") if isinstance(mon, dict) else None
        if not isinstance(mon, dict) or not isinstance(mon.get("species"), str) or type(level) is not int or isinstance(level, bool):
            raise ProtocolError("east trainer party differs: " + trainer_id)
    return row


def load_east_trainer_rows(source, maps=EAST_TRAINER_MAPS):
    """Trainers on the east road. Rows already in an export stay untouched."""
    wanted = set(maps)
    found = {}
    for index in range(1, 8):
        relative = f"data/contentCache/package-{index}-trainers-trainers.json"
        records = source.read(relative).get("records")
        if not isinstance(records, dict):
            raise ProtocolError("trainer package records missing: " + relative)
        for trainer_id, digest in records.items():
            if not isinstance(trainer_id, str) or ":objects:" not in trainer_id:
                continue
            map_id = trainer_id.rsplit(":objects:", 1)[0]
            if map_id not in wanted or trainer_id in found:
                continue
            chunk_rel = f"data/contentCache/chunks-v2/{digest[:2]}/{digest}.json"
            path = source.build / "Source" / chunk_rel
            if not path.is_file():
                raise ProtocolError("east trainer chunk missing: " + trainer_id)
            found[trainer_id] = east_trainer_row(
                trainer_id, digest, path.read_bytes(), source.manifest.get(chunk_rel))
    return found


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


def indoor_encounter_map(model):
    """True when pokered rolls land encounters on this floor without a grass tile.

    Indoor maps from FIRST_INDOOR_MAP onward, except FOREST, encounter on
    passable land. Diglett's Cave is that floor. A Center shares the map id
    range and has no grass table, so a zero rate stays out.
    """
    data = getattr(model, "source_data", None) or {}
    map_id = data.get("source_map_id")
    tileset = data.get("tileset") if isinstance(data.get("tileset"), dict) else {}
    constant = tileset.get("constant")
    rate = ((data.get("encounters") or {}).get("grass") or {}).get("rate_byte")
    if type(map_id) is not int or isinstance(map_id, bool) or not 0x25 <= map_id <= 255:
        return False
    if not isinstance(constant, str) or constant == "FOREST":
        return False
    if type(rate) is not int or isinstance(rate, bool) or rate <= 0:
        return False
    return not any(cell for row in model.grass for cell in row)


def indoor_floor_lane(model, origin, occupied):
    """Nearest reciprocal passable pair that is not a warp.

    The Route 2 door is a warp on the far side of Diglett's Cave. Leaving it
    out of the lane keeps the walk on the Route 11 entrance.
    """
    occupied = set(occupied or ())
    warps = set(getattr(model, "warps", ()) or ())
    back = {"up": "down", "down": "up", "left": "right", "right": "left"}
    candidates = []
    for y in range(model.height):
        for x in range(model.width):
            point = (x, y)
            if model.collision[y][x] or point in occupied or point in warps:
                continue
            for direction, (dx, dy) in DIRECTIONS.items():
                other = (x + dx, y + dy)
                if (not model.inside(other) or model.collision[other[1]][other[0]]
                        or other in occupied or other in warps):
                    continue
                forward = model.terrain_step(point, direction)
                reverse = model.terrain_step(other, back[direction])
                if not (forward and reverse and forward.destination == other and reverse.destination == point
                        and forward.kind != "ledge" and reverse.kind != "ledge"):
                    continue
                try:
                    route = model.path(origin, {point}, occupied)
                except ProtocolError:
                    break
                candidates.append((len(route), point, other))
                break
    if not candidates:
        raise ProtocolError("no reachable reciprocal source floor lane")
    _, first, second = min(candidates)
    return first, second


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
            "bill": self._phase_bill,
            "burgled-rocket": self._phase_burgled_rocket,
            "route5": self._phase_route5,
            "underground": self._phase_underground,
            "route6": self._phase_route6,
            "vermilion-center": self._phase_vermilion_center,
            "vermilion-mart": self._phase_vermilion_mart,
            "ss-anne": self._phase_ss_anne,
            "teach-cut": self._phase_teach_cut,
            "surge-prep": self._phase_surge_prep,
            "surge": self._phase_surge,
            "route9": self._phase_route9,
            "rock-tunnel": self._phase_rock_tunnel,
            "lavender": self._phase_lavender,
            "celadon-road": self._phase_celadon_road,
            "celadon-center": self._phase_celadon_center,
            "celadon-mart": self._phase_celadon_mart,
            "erika-prep": self._phase_erika_prep,
            "erika": self._phase_erika,
            "game-corner": self._phase_game_corner,
            "hideout-key": self._phase_hideout_key,
            "hideout-giovanni": self._phase_hideout_giovanni,
            "hideout-exit": self._phase_hideout_exit,
            "tower-rival": self._phase_tower_rival,
            "tower-ghost": self._phase_tower_ghost,
            "tower-flute": self._phase_tower_flute,
            "snorlax": self._phase_snorlax,
            "fuchsia-road": self._phase_fuchsia_road,
            "safari": self._phase_safari,
            "strength": self._phase_strength,
            "koga-prep": self._phase_koga_prep,
            "koga": self._phase_koga,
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

    def _hidden_actors(self):
        """Source actors whose visibility is false for the current quest flags.

        A missing flag is not true, matching appearsIf. The doorstep cop stands
        on the south door until the ticket, then the east cop takes that watch.
        """
        if self.config.get("segment") != "brock":
            return set()
        flags = lookup(self.state, "session.flags.quest")
        if not isinstance(flags, dict):
            flags = {}
        hidden = set()
        for object_id, flag_name, equals in CERULEAN_GUARD_VISIBILITY:
            if (flags.get(flag_name) is True) != equals:
                hidden.add(object_id)
        return hidden

    def _floor_objects(self):
        """Collected items and actors the source is not currently showing."""
        return self._taken_objects() | self._hidden_actors()

    def _block_trainers(self, spare=None):
        """Block undefeated sight. spare keeps that trainer's own sight open."""
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        if spare:
            defeated.add(spare)
        self._route_blocks = route_blocks(
            self.models, self.source_trainers.values(), defeated, self._floor_objects())

    def _floor_reaches(self, model, goal, trainers, defeated):
        """True when this room reaches the goal once every sight line is open.

        Mt. Moon B2F's south stairwell is a separate room. Beating the Rocket
        there does not open a walk to the fossil; the stairs do.
        """
        opened = set(defeated)
        for trainer in trainers:
            if isinstance(trainer, dict) and isinstance(trainer.get("id"), str):
                opened.add(trainer["id"])
        blocks = route_blocks({model.name: model}, trainers, opened, self._floor_objects()).get(model.name, set())
        try:
            model.path(self.position(), set(goal), blocks)
        except ProtocolError as error:
            if not str(error).startswith("no source-valid"):
                raise
            return False
        return True

    def _fights_along_route(self, itinerary, target_id, goal, goal_origin, roster, defeated):
        """Trainers whose sight covers a leg of the route just found.

        Nearest on that leg first. The next leg sees them as already fought.
        """
        current_zone, current_cell = self.state.get("zone_id"), self.position()
        legs = []
        for point, _kind, _detail, destination in itinerary:
            legs.append((current_zone, current_cell, {point}))
            if not (isinstance(destination, tuple) and len(destination) == 2
                    and isinstance(destination[0], str)):
                break
            current_zone, current_cell = destination
        if goal is not None and goal_origin is not None and current_zone == target_id:
            goals = set(goal) if isinstance(goal, set) else {goal}
            legs.append((target_id, goal_origin, goals))
        fought = []
        done = set(defeated)
        gone = self._floor_objects()
        for zone, origin, goals in legs:
            model = self.models.get(zone)
            if model is None:
                raise ProtocolError("route leg map is not loaded: " + str(zone))
            here = [row for row in roster if row.get("map_id") == zone]
            pending = plan_required_fights(model, origin, goals, here, done, gone, goals)
            for trainer_id in pending:
                if trainer_id not in fought:
                    fought.append(trainer_id)
                done.add(trainer_id)
        return fought

    def _required_fights(self, target_id, goal=None):
        """Sight trainers who block this route, nearest first. A clear path is none."""
        if goal is not None and self.state.get("zone_id") == target_id:
            model = self.models[target_id]
            trainers = [row for row in self.source_trainers.values() if row.get("map_id") == target_id]
            defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
            if self._floor_reaches(model, goal, trainers, defeated):
                # A taken item is floor. The reach check already drops it; the
                # fight plan has to use the same tiles or it asks for a trainer
                # after the room is open.
                return plan_required_fights(
                    model, self.position(), goal, trainers, defeated, self._floor_objects())
        roster = [row for row in self.source_trainers.values()
                  if isinstance(row, dict) and isinstance(row.get("id"), str)]
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        fought = []
        # The Vermilion tree is collision, not a trainer. Planning may cross
        # it; the walk seals it again and Cut opens the real tile. East trees
        # work the same way: the preview opens every tree the path needs, and
        # the walk cuts the earliest one before the next slice.
        tree_model, tree_cell = None, None
        if self._vermilion_tree_gap(target_id, goal):
            tree_model, tree_cell = self._vermilion_tree_cell()
            tree_model.collision[tree_cell[1]][tree_cell[0]] = 0
        east_snapshot = self._preview_east_cuts(target_id, goal)
        try:
            # One sight-free route names the maps that can block it. Searching
            # every Kanto trainer spends the slice clock before the first Rocket.
            # Blocks still include every other sight line, so the walk does not.
            sight_free = {row["id"] for row in roster}
            self._route_zones = None
            self._route_blocks = route_blocks(self.models, roster, sight_free, self._floor_objects())
            if self._reach_cost(target_id, goal) is None:
                raise ProtocolError("no trainer opens a path to the required goal")
            itinerary = list(self._route_itinerary or [])
            goal_origin = self._route_goal_origin
            zones = self._route_zones or {self.state.get("zone_id"), target_id}
            # The east road's later trainers are one map each. A world search
            # per sight line spends the slice before the gym door opens.
            if getattr(self, "_celadon_ready", False):
                self._route_blocks = route_blocks(
                    self.models, roster, defeated, self._floor_objects())
                if self._reach_cost(target_id, goal) is not None:
                    return []
                return self._fights_along_route(
                    itinerary, target_id, goal, goal_origin, roster, defeated)
            trainers = route_sight_trainers(roster, zones)
            for _ in range(len(trainers) + 1):
                done = defeated | set(fought)
                self._route_blocks = route_blocks(self.models, roster, done, self._floor_objects())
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
                    self._route_blocks = route_blocks(self.models, roster, done | {trainer["id"]}, self._floor_objects())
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
            self._restore_snapshot(east_snapshot)
            if tree_model is not None:
                tree_model.collision[tree_cell[1]][tree_cell[0]] = 1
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

    def _reach_grass(self, names=None):
        """Route 24, then Route 25. A missing lane is not a reason to fight."""
        names = GRASS_MAPS if names is None else names
        self._block_trainers()
        for name in names:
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
                # The cave floor is not tall grass. Encounters still roll there,
                # and Route 11's grass is a different table.
                if indoor_encounter_map(self.model()):
                    try:
                        return indoor_floor_lane(self.model(), self.position(), self.occupied())
                    except ProtocolError as floor_error:
                        if str(floor_error) != "no reachable reciprocal source floor lane":
                            raise
        if names == GRASS_MAPS:
            raise ProtocolError("no grass lane outside trainer sight on Route 24 or 25")
        raise ProtocolError("no grass lane outside trainer sight on " + ", ".join(names))

    def _needs_center(self, mon):
        return mon["hp"] * 2 <= mon["maxHP"] or mon.get("status") not in (None, "none")

    def _grass_until(self, done, capture, center="CeruleanPokecenter", species="bellsprout", grass_maps=None, *, medicine=False, heal_any=False):
        self._wild_only = True
        # The tunnel bird has to finish its own KO. Other grinds still skip potions.
        self._suppress_medicine = not medicine
        self._allowed_trainer = None
        self._block_trainers()
        lane = None
        visits = 0
        try:
            while not done():
                self.segment_gate(battle=True)
                if len(self.summary["training"]) >= self.config.get("max_training_battles", 256):
                    raise ProtocolError("real training budget exhausted before target")
                lead = self.party()[0]
                if heal_any:
                    hurt = lead.get("hp") != lead.get("maxHP") or lead.get("status") not in (None, "none")
                else:
                    hurt = self._needs_center(lead)
                if hurt:
                    self.training_mode = None
                    self.heal_here(center)
                    lane = None
                    if done():
                        return
                if capture and self.quantity("pokeBall") <= 0:
                    raise ProtocolError("Poké Balls ran out before a " + species + " was caught")
                on_grass = grass_maps is None and self._on_grass_map()
                if grass_maps is not None:
                    on_grass = self.state.get("zone_id") in {self.zone(name) for name in grass_maps}
                if not on_grass or lane is None:
                    lane = self._reach_grass(grass_maps)
                if capture:
                    self.capture_pending = True
                    self._catch_species = species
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
        # Route 10 Voltorb outspeeds Spearow. A failed run is an Electric hit,
        # and a blackout on this segment does not menu-save. Wartortle ends it.
        fleeing = getattr(self, "_flee_species", None)
        if fleeing and self.training_mode == "train" and battle.get("trainerName") is None:
            enemy = (battle.get("enemy") or {}).get("species")
            if enemy in fleeing:
                cover = tunnel_voltorb_cover(
                    self.party(), lookup(self.state, "session.party.active"))
                if cover is not None and self.battle_switch(cover, options, "voltorb-cover"):
                    return True
                return False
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

    def _lead_past_surge(self):
        """Surge left Diglett in front. Water clears the east grass trainers.

        A four-mon grass fight on Diglett held the slice open until the memory
        cap. Wartortle stays in front once he is there, so Erika's own lead
        is left alone.
        """
        if not getattr(self, "_celadon_ready", False):
            return None
        # Koga's table can name Diglett or Spearow. That lead stays in front.
        # A planned water lead still moves the Squirtle line up.
        planned = getattr(self, "_planned_lead", None)
        if planned and planned not in SQUIRTLE_LINE:
            return None
        party = self.party()
        if not party or party[0].get("species") in SQUIRTLE_LINE:
            return None
        match = next((mon for mon in party
                      if mon.get("species") in SQUIRTLE_LINE and mon.get("hp", 0) > 0), None)
        if match is None:
            return None
        return self._lead_species(match["species"])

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

    def _ensure_vermilion(self):
        """Load the Vermilion trainer and shop export onto this Cerulean segment.

        The file hash is the staged manifest check. The projection's extra
        source pins stay out of this path, and the journey stays brock-saved.
        """
        self._ensure_cerulean()
        if getattr(self, "_vermilion_ready", False):
            return
        export = StagedSource(self.build_evidence).read("dev/vermilionJourney.json")
        trainers = export.get("trainers")
        scenes = export.get("scenes")
        species = export.get("cut_species")
        shops = export.get("shops")
        if not isinstance(trainers, dict) or ANNE_RIVAL not in trainers:
            raise ProtocolError("Vermilion trainer export is missing the Anne rival")
        if not isinstance(scenes, dict) or "trash" not in scenes or "rival" not in scenes:
            raise ProtocolError("Vermilion scene export is missing the ship or the gym")
        if not isinstance(species, list) or "bellsprout" not in species:
            raise ProtocolError("Vermilion Cut species export is missing Bellsprout")
        if not isinstance(shops, dict):
            raise ProtocolError("Vermilion shop export is missing")
        self.vermilion = export
        merged = copy.deepcopy(trainers)
        merged[ANNE_RIVAL] = anne_rival_row(merged[ANNE_RIVAL], self.starter)
        self.source_trainers.update(merged)
        self.export.setdefault("shops", {}).update(copy.deepcopy(shops))
        self._vermilion_ready = True

    def _buy_up_to(self, mart_name, item, target, floor=None):
        zone = self.zone(mart_name)
        clerk = zone + ":objects:1"
        self.require_shop_stock(clerk, item)
        price = self.export["shops"][clerk]["prices"][item]
        if self.quantity(item) < target:
            count = min(target - self.quantity(item), self.inventory()["money"] // price)
            if count:
                self.travel(zone)
                count = min(target - self.quantity(item), self.inventory()["money"] // price)
                if count:
                    self.buy_item(clerk, item, count, price)
        if floor is not None and self.quantity(item) < floor:
            raise ProtocolError("shop cannot fund the " + item + " reserve at " + mart_name)

    def _clear_path(self, map_name, goal=None):
        """Fight the first sight trainer on this path, then walk it.

        One fight ends the slice. A trainer with no sight cannot open a path;
        that stop is reported rather than patched in Source.
        """
        zone = self.zone(map_name)
        if isinstance(goal, tuple):
            goal = {goal}
        pending = self._required_fights(zone, goal)
        if pending:
            self.fight(pending[0])
            raise SegmentYield()
        self._block_trainers()
        self.travel(zone, goal)

    def _phase_bill(self):
        self._ensure_vermilion()
        if self.quantity("ssTicket") == 1 and self.flag("EVENT_LEFT_BILLS_HOUSE_AFTER_HELPING"):
            return
        # Vermilion Mart does not sell Potion. Buy them here, before Route 25.
        self._buy_up_to("CeruleanMart", "potion", ROAD_POTIONS, POTION_STOCK)
        if self.quantity("ssTicket") != 1:
            self._clear_path("BillsHouse")
            if not self.flag("EVENT_USED_CELL_SEPARATOR_ON_BILL"):
                self.bill_scene()
            self.reward(TICKET, "ssTicket", "EVENT_GOT_SS_TICKET")
            self.interact(source_id=TICKET)
            if self.quantity("ssTicket") != 1:
                raise ProtocolError("repeated Ticket gift duplicated item")
        self._clear_path("Route25")
        if not self.flag("EVENT_LEFT_BILLS_HOUSE_AFTER_HELPING"):
            raise ProtocolError("Bill house departure hook missing")

    def _exit_trashed_house_north(self):
        """The Rocket's tiles are fenced off the main street. The house joins them.

        The ticket hides the doorstep cop, so the south door is on the street
        from the north gate. The north door opens beside the trigger. A direct
        city path does not exist.
        """
        house = self.zone("CeruleanTrashedHouse")
        city = self.zone("CeruleanCity")
        if self.state.get("zone_id") == city and self.position() in {(27, 9), (30, 7), (30, 9)}:
            return
        if self.state.get("zone_id") != house:
            self.travel(house)
        self.warp(city, event_id=house + ":warps:3")

    def _phase_burgled_rocket(self):
        # The Rocket starts on the city tiles beside the burgled house. The
        # house visit is the next slice, after the win has menu-saved.
        self._ensure_vermilion()
        if not self.defeated(THIEF):
            self._exit_trashed_house_north()
            self.fight(THIEF)
        if (not self.defeated(THIEF) or self.quantity("tm28") != 1
                or not self.flag("EVENT_BEAT_CERULEAN_ROCKET_THIEF")
                or not self.flag("TOGGLE_CERULEAN_ROCKET")):
            raise ProtocolError("burgled house Rocket did not give TM28")
        if self._segment_save_due():
            raise SegmentYield()
        self.travel(self.zone("CeruleanTrashedHouse"))

    def _phase_route5(self):
        self._ensure_vermilion()
        self._clear_path("Route5")

    def _phase_underground(self):
        self._ensure_vermilion()
        self._clear_path("UndergroundPathRoute6")

    def _phase_route6(self):
        self._ensure_vermilion()
        self._clear_path("VermilionCity")

    def _phase_vermilion_center(self):
        self._ensure_vermilion()
        self.heal_here("VermilionPokecenter")

    def _phase_vermilion_mart(self):
        # Repels only. This clerk has no Potion, and a Super Potion is not one.
        self._ensure_vermilion()
        floor = 1 if self.quantity("repel") == 0 else None
        self._buy_up_to("VermilionMart", "repel", REPEL_STOCK, floor)

    def _anne_trigger(self):
        trigger = self.vermilion["scenes"]["rival"]["variants"][0]["trigger"]
        model = self.models[self.zone("SSAnne2F")]
        return (trigger["x"] + model.padding, trigger["y"])

    def _board_anne(self):
        try:
            self._clear_path("VermilionDock")
        except ProtocolError as error:
            if "no trainer opens a path" not in str(error) and not self._path_error(error):
                raise
            # The sailor stands on one dock door. With a ticket he does not
            # push the player; the other warp is the boarding tile.
            self.travel(self.zone("VermilionCity"))
            self.interact(source_id=SAILOR)
            self.drain()
            self.travel(self.zone("VermilionDock"))
        self.travel(self.zone("SSAnne1F"))

    def _reach_anne_rival(self):
        trigger = self._anne_trigger()
        if self.state.get("zone_id") != self.zone("SSAnne2F"):
            self._clear_path("SSAnne1F")
            self.navigate((3, 7))
            self.navigate((3, 6))
            self.warp(self.zone("SSAnne2F"), event_id="pokered:SS_ANNE_1F:warps:9")
        self._engaging = ANNE_RIVAL
        try:
            pending = self._required_fights(self.zone("SSAnne2F"), {trigger})
            if pending:
                self.fight(pending[0])
                raise SegmentYield()
            self._block_trainers()
            self.travel(self.zone("SSAnne2F"), {trigger})
            if not self.defeated(ANNE_RIVAL) and self.position() == trigger:
                self.send("wait 8")
                self.drain()
        finally:
            self._engaging = None
        if not self.defeated(ANNE_RIVAL) or not any(
                row.get("trainer_id") == ANNE_RIVAL and row.get("won")
                for row in self.summary["source_receipts"]):
            raise ProtocolError("actual positional Anne rival battle receipt missing")

    def _phase_ss_anne(self):
        self._ensure_vermilion()
        if not self.flag("EVENT_GOT_HM01"):
            if not self.defeated(ANNE_RIVAL):
                self._board_anne()
                self._reach_anne_rival()
            # The captain's HM is a gift, not part of the rival's menu save.
            if self._segment_save_due():
                raise SegmentYield()
            # Blue is authored on this warp. A beaten trainer keeps that tile,
            # and he has already left, so the door is the only way in.
            self._release_captain_door()
            self.travel(self.zone("SSAnneCaptainsRoom"))
            self.reward(CAPTAIN, "hm01", "EVENT_GOT_HM01")
            self.interact(source_id=CAPTAIN)
            if self.quantity("hm01") != 1:
                raise ProtocolError("repeated source gift duplicated item: hm01")
        if not self.flag("EVENT_SS_ANNE_LEFT"):
            self._depart_anne()

    def _release_captain_door(self):
        """Drop Blue's authored tile once the source has hidden him.

        That tile is the captain's warp. Leaving it blocked makes the room
        unreachable. A rival who has not been fought still stands there.
        """
        if not self.defeated(ANNE_RIVAL):
            return
        self._block_trainers()
        deck = self.zone("SSAnne2F")
        model = self.models[deck]
        door = next((event for event in model.events["warps"] if event.get("id") == deck + ":warps:9"), None)
        if door is None:
            raise ProtocolError("captain door warp missing on S.S. Anne 2F")
        tiles = self._route_blocks.get(deck)
        if tiles is not None:
            tiles.discard((door["x"], door["y"]))

    def _depart_anne(self):
        if self.flag("EVENT_SS_ANNE_LEFT"):
            return
        self.travel(self.zone("SSAnne1F"))
        self.navigate((25, 7))
        self.navigate((26, 1))
        self.step(self.model().terrain_step(self.position(), "up"))
        self.send("wait 2")
        self.drain()
        if self.state["zone_id"] == self.zone("VermilionDock"):
            self.navigate((14, 1))
            self.step(self.model().terrain_step(self.position(), "up"))
            self.send("wait 2")
            self.drain()
        if self.state["zone_id"] != self.zone("VermilionCity") or not self.flag("EVENT_SS_ANNE_LEFT"):
            raise ProtocolError("actual post-HM01 ship exit/departure did not commit")

    def _teach_cut(self):
        species = set(self.vermilion["cut_species"])
        index = next((i for i, mon in enumerate(self.party(), 1) if mon["species"] == "bellsprout"), None)
        if index is None:
            index = next((i for i, mon in enumerate(self.party(), 1) if mon["species"] in species), None)
        if index is None:
            raise ProtocolError("no owned Cut user")
        if "cut" in self.party()[index - 1]["moves"]:
            return index
        before = copy.deepcopy(self.party()[index - 1])
        quantity = self.quantity("hm01")
        self.send("press b")
        self.pause_option("ITEM")
        self.send("press a")
        self.require(root="bag", **{"bag.phase": "list"})
        slots = self.inventory()["slots"]
        selected = next((i for i, slot in enumerate(slots, 1) if slot["id"] == "hm01"), None)
        if selected is None:
            raise ProtocolError("actual Captain HM01 missing from Bag")
        self.select("bag.selected", selected)
        self.send("press a")
        self.require(**{"bag.phase": "actions"})
        self.select("bag.menu.selected", 1)
        self.send("press a")
        self.require(root="party")
        self.select("party_ui.selected", index)
        self.send("press a")
        self.require(root="learning")
        for _ in range(160):
            if self.state.get("root") != "learning":
                break
            if lookup(self.state, "learning.input_blocked"):
                self.send("wait 2")
                continue
            phase = lookup(self.state, "learning.phase")
            if phase == "message":
                if lookup(self.state, "learning.dialog_ready"):
                    self.send("press a")
                else:
                    self.send("wait 3")
            elif phase == "ask":
                self.select("learning.selected", 1)
                self.send("press a")
            elif phase == "replace":
                known = sequence(lookup(self.state, "learning.known_moves"), "known moves")
                replace = next((i for i, move in enumerate(known, 1)
                                if move["key"] not in {"cut", "fly", "surf", "strength", "flash"}), None)
                if replace is None:
                    raise ProtocolError("no replaceable Cut slot")
                self.select("learning.selected", replace)
                self.send("press a")
            elif phase == "confirm":
                self.select("learning.selected", 1)
                self.send("press a")
            elif phase == "idle":
                self.send("wait 2")
            else:
                raise ProtocolError("unexpected Teaching phase: " + str(phase))
        else:
            raise ProtocolError("Teaching input bound exhausted")
        mon = self.party()[index - 1]
        if "cut" not in mon["moves"] or self.quantity("hm01") != quantity or mon["species"] != before["species"]:
            raise ProtocolError("actual Teaching did not learn reusable HM01")
        self.send("press b")
        self.require(root="overworld")
        self.checkpoint("vermilion-actual-teaching-cut")
        return index

    def _phase_teach_cut(self):
        self._ensure_vermilion()
        if not self.flag("EVENT_SS_ANNE_LEFT"):
            self._depart_anne()
        if self.quantity("hm01") != 1 or not self.flag("EVENT_GOT_HM01"):
            raise ProtocolError("Cut teaching requires the captain's HM01")
        self._teach_cut()

    def _surge_party_plan(self):
        owned = any(mon.get("species") in ("diglett", "dugtrio") for mon in self.party())
        plan = party_surge_plan(self.party(), None if owned else diglett_candidate())
        self.summary["surge_plan"] = plan
        return plan

    def _phase_surge_prep(self):
        # Electric is 2x into Wartortle. Catch and grind only while the live
        # table is under 90%. The template level is not the live gate.
        self._ensure_vermilion()
        plan = self._surge_party_plan()
        if plan.get("catch") == "diglett":
            self._clear_path("DiglettsCave")

            def caught():
                return any(mon.get("species") in ("diglett", "dugtrio") for mon in self.party())

            self._grass_until(
                caught, capture=True, center="VermilionPokecenter",
                species="diglett", grass_maps=("DiglettsCave", "Route11"))
            plan = party_surge_plan(self.party())
            self.summary["surge_plan"] = plan
        if plan["ready"]:
            self._lead_species(plan["lead"])
            return
        species = plan["grind_species"]
        family = SPECIES_FAMILY.get(species, (species,))
        self._lead_species(species)
        cave = species in ("diglett", "dugtrio")
        if cave:
            self._clear_path("DiglettsCave")

        def trained():
            lead = self.party()[0]
            if lead.get("species") not in family:
                raise ProtocolError("grind lead left the front of the party")
            current = party_surge_plan(self.party())
            self.summary["surge_plan"] = current
            return current["ready"]

        self._grass_until(
            trained, capture=False,
            center="VermilionPokecenter" if cave else "CeruleanPokecenter",
            species=species,
            grass_maps=("DiglettsCave", "Route11") if cave else None)

    def _vermilion_cut_ready(self):
        sites = (getattr(self, "vermilion", None) or {}).get("cut_sites")
        return self.config.get("segment") == "brock" and isinstance(sites, list) and bool(sites)

    def _vermilion_tree_cell(self):
        """Padded city cell the authored Vermilion Cut target stands on."""
        site = self.vermilion["cut_sites"][0]
        target = site["targets"][0]
        model = self.models[self.zone("VermilionCity")]
        return model, (target["x"] + model.padding, target["y"])

    def _seal_vermilion_tree(self):
        """Put the authored tree back. Leaving the city reloads that solid tile."""
        model, cell = self._vermilion_tree_cell()
        model.collision[cell[1]][cell[0]] = 1

    def _refresh_vermilion_tree(self):
        """A resumed save can already be past the tree. The host grid still has the source tile."""
        if self.client is None or self.state.get("zone_id") != self.zone("VermilionCity"):
            return
        self._apply_vermilion_world()
        _model, cell = self._vermilion_tree_cell()
        self._vermilion_tree_open = _model.collision[cell[1]][cell[0]] == 0

    def _sync_vermilion_tree(self):
        if self.state.get("zone_id") == self.zone("VermilionCity"):
            self._refresh_vermilion_tree()
            return
        if getattr(self, "_vermilion_tree_open", False):
            self._seal_vermilion_tree()
            self._vermilion_tree_open = False

    def _sight_free_reaches(self, target_id, goal=None):
        roster = [row for row in self.source_trainers.values()
                  if isinstance(row, dict) and isinstance(row.get("id"), str)]
        saved = getattr(self, "_route_blocks", None)
        try:
            self._route_blocks = route_blocks(
                self.models, roster, {row["id"] for row in roster}, self._floor_objects())
            return self._reach_cost(target_id, goal) is not None
        finally:
            self._route_blocks = saved

    def _east_trees_need_vermilion(self, target_id, goal=None):
        """True when an east Cut still needs the Vermilion tree open beside it.

        Called with that city cell already open. Rock Tunnel is behind both
        trees: opening either one alone does not leave the gym door.
        """
        sites = [site for site in self._east_sites() if not self._site_is_open(site)]
        if not sites:
            return False
        snapshot = self._collision_snapshot(sites)
        model, cell = self._vermilion_tree_cell()
        try:
            for site in sites:
                self._write_site(site, "after")
            if not self._sight_free_reaches(target_id, goal):
                return False
            model.collision[cell[1]][cell[0]] = 1
            try:
                return not self._sight_free_reaches(target_id, goal)
            finally:
                model.collision[cell[1]][cell[0]] = 0
        finally:
            self._restore_snapshot(snapshot)

    def _vermilion_tree_gap(self, target_id, goal=None):
        """True when the Vermilion Cut tree is still between here and target.

        A city reload restores the source tree, so an open host cell from an
        earlier visit is sealed again once we have left Vermilion City. The
        tree can be necessary together with a later east tree.
        """
        if not self._vermilion_cut_ready():
            return False
        self._sync_vermilion_tree()
        if getattr(self, "_vermilion_tree_open", False):
            return False
        self._seal_vermilion_tree()
        if self._sight_free_reaches(target_id, goal):
            return False
        model, cell = self._vermilion_tree_cell()
        model.collision[cell[1]][cell[0]] = 0
        try:
            # A Vermilion-only miss walks the whole map budget. The east trees
            # answer the same question with one hit and one doorstep miss.
            if not getattr(self, "_celadon_ready", False):
                return self._sight_free_reaches(target_id, goal)
            return self._east_trees_need_vermilion(target_id, goal)
        finally:
            model.collision[cell[1]][cell[0]] = 1

    def _step_beyond_cut(self, cell):
        """Stand past an open Cut tile. A reloaded tree then stays behind the save."""
        cell = tuple(cell)
        approach = self.position()
        if approach != cell:
            self.navigate({cell})
        dx, dy = cell[0] - approach[0], cell[1] - approach[1]
        if dx == 0 and dy == 0:
            return
        beyond = (cell[0] + dx, cell[1] + dy)
        model = self.model()
        if (model.inside(beyond) and not model.collision[beyond[1]][beyond[0]]
                and beyond not in model.warps):
            self.navigate({beyond})

    def _open_vermilion_tree_toward(self, target_id, goal=None):
        if getattr(self, "_cutting_tree", False):
            return
        if self._vermilion_tree_gap(target_id, goal):
            self._cut_vermilion_tree()
            # Continue reloads the source map bed. Save on the far side of the
            # tile, or the next slice is stuck cutting the same tree.
            if (self.config.get("segment") == "brock" and getattr(self, "_celadon_ready", False)
                    and self._east_needed_sites(target_id, goal)):
                _model, cell = self._vermilion_tree_cell()
                self._step_beyond_cut(cell)
                raise SegmentYield()

    def _cut_user(self):
        party = self.party()
        index = next((i for i, mon in enumerate(party, 1)
                      if mon.get("species") == "bellsprout" and "cut" in (mon.get("moves") or [])), None)
        if index is None:
            index = next((i for i, mon in enumerate(party, 1)
                          if "cut" in (mon.get("moves") or [])), None)
        if index is None:
            raise ProtocolError("Vermilion tree blocks the path and no owned mon knows Cut")
        return index

    def _field_cut_vermilion(self):
        """Cut the authored Vermilion tree, then trust the live collision grid."""
        index = self._cut_user()
        self.travel(self.zone("VermilionCity"))
        _model, cell = self._vermilion_tree_cell()
        self.navigate(set(self.model().approaches(cell)))
        direction = next((name for name, (dx, dy) in DIRECTIONS.items()
                          if (self.position()[0] + dx, self.position()[1] + dy) == cell), None)
        if direction is None:
            raise ProtocolError("no actual adjacent tree pose")
        self.face(direction)
        self.send("press b")
        self.pause_option("POKEMON")
        self.send("press a")
        self.require(root="party")
        self.select("party_ui.selected", index)
        self.send("press a")
        options = sequence(lookup(self.state, "party_ui.menu.options"), "actual field actions")
        if options.count("CUT") != 1:
            raise ProtocolError("actual party field menu lacks CUT")
        self.select("party_ui.menu.selected", options.index("CUT") + 1)
        self.send("press a")
        self.require(root="fieldMove", **{"field_move.phase": "confirm"})
        self.select("field_move.menu.selected", 2)
        self.send("press a")
        self.require(**{"field_move.phase": "announce"})
        count = getattr(self, "_vermilion_cuts", 0) + 1
        self._vermilion_cuts = count
        self.checkpoint("vermilion-field-cut-announce-" + str(count))
        self.send("press a", "record vermilion-cut-effect-" + str(count) + " 12")
        self.require(root="overworld", **{"field_move.lastResult.ok": True})
        observed = self.observe("vermilion-world")
        site = self.vermilion["cut_sites"][0]
        padding = self.model().padding
        cut_cells = [{"x": row["x"] + padding, "y": row["y"], "key": row["after"]} for row in site["cells"]]
        by_position = {(row["x"], row["y"]): row["key"] for row in observed.get("cells") or []}
        if any(by_position.get((row["x"], row["y"])) != row["key"] for row in cut_cells):
            raise ProtocolError("actual Cut source block differs from declared replacement")
        self._apply_vermilion_world(observed)
        self.checkpoint("vermilion-field-cut-tree-" + str(count))

    def _cut_vermilion_tree(self):
        self._cutting_tree = True
        try:
            self._field_cut_vermilion()
            self._vermilion_tree_open = True
        finally:
            self._cutting_tree = False

    def _apply_vermilion_world(self, value=None):
        if value is None:
            value = self.observe("vermilion-world")
        if value.get("zone_id") != self.state.get("zone_id"):
            raise ProtocolError("world observation belongs to another map")
        model = self.model()
        collision = value.get("collision")
        if (not isinstance(collision, list) or len(collision) != model.height
                or any(not isinstance(row, list) or len(row) != model.width
                       or any(type(cell) is not int or cell not in (0, 1) for cell in row)
                       for row in collision)):
            raise ProtocolError("invalid actual world collision observation")
        model.collision = copy.deepcopy(collision)

    def _inspect_can(self, can):
        point = (can["x"] + self.model().padding, can["y"])
        self.navigate(set(self.model().approaches(point)))
        direction = next((name for name, (dx, dy) in DIRECTIONS.items()
                          if (self.position()[0] + dx, self.position()[1] + dy) == point), None)
        if direction is None:
            raise ProtocolError("no adjacent source can pose")
        self.face(direction)
        # A is consumed before the trash script publishes its id. The gym
        # opened the faced can two frames later, still on that same tile.
        self.send("press a", "wait 4")
        for _ in range(8):
            if lookup(self.state, "event.id") == can["id"]:
                break
            if self.state.get("root") not in ("overworld", "dialog", "event"):
                break
            self.send("wait 2")
        if lookup(self.state, "event.id") != can["id"]:
            raise ProtocolError("actual hidden can dispatch differs")
        self.drain()

    def _open_surge_locks(self):
        cans = self.vermilion["scenes"]["trash"]["cans"]
        table = self.vermilion["scenes"]["trash"]["table"]
        attempts = 0
        limit = self.config.get("max_puzzle_attempts", 240)
        while not self.flag("EVENT_2ND_LOCK_OPENED"):
            for can in cans:
                if attempts >= limit:
                    raise ProtocolError("actual Surge puzzle attempt bound exhausted")
                self._inspect_can(can)
                attempts += 1
                if self._segment_save_due():
                    raise SegmentYield()
                if self.flag("EVENT_1ST_LOCK_OPENED"):
                    candidates = list(dict.fromkeys([0] + table[can["index"]][1:]))
                    for candidate in candidates:
                        if attempts >= limit:
                            raise ProtocolError("actual Surge puzzle attempt bound exhausted")
                        self._inspect_can(cans[candidate])
                        attempts += 1
                        if self._segment_save_due():
                            raise SegmentYield()
                        if self.flag("EVENT_2ND_LOCK_OPENED") or not self.flag("EVENT_1ST_LOCK_OPENED"):
                            break
                if self.flag("EVENT_2ND_LOCK_OPENED"):
                    break
        self._apply_vermilion_world()
        self.checkpoint("vermilion-surge-switches-open")

    def _surge_goals(self):
        model = self.models[self.zone("VermilionGym")]
        event = next(item for item in model.events["objects"] if item["id"] == SURGE)
        return set(model.approaches((event["x"], event["y"])))

    def _require_thunder_badge(self):
        if (not all(self.flag(flag) for flag in ("BADGE_THUNDER", "EVENT_BEAT_LT_SURGE", "EVENT_GOT_TM24"))
                or self.quantity("tm24") != 1):
            raise ProtocolError("actual Surge win/badge/TM24 transaction missing")

    def _enter_surge_gym(self):
        # The cave walk, the Cut, and the trash cans already filled a slice.
        # Saving inside the gym keeps the next process on the battle alone.
        # Walking in with the locks already open saves before that battle too.
        entered = self.state.get("zone_id") != self.zone("VermilionGym")
        if entered:
            self._clear_path("VermilionGym")
        if not self.flag("EVENT_2ND_LOCK_OPENED"):
            self._open_surge_locks()
            entered = True
        else:
            self._apply_vermilion_world()
        if entered and self.config.get("segment") == "brock":
            raise SegmentYield()

    def _phase_surge(self):
        self._ensure_vermilion()
        self._enter_surge_gym()
        if self.defeated(SURGE):
            self._require_thunder_badge()
            self.checkpoint("vermilion-surge-badge-tm24")
            return
        pending = self._required_fights(self.zone("VermilionGym"), self._surge_goals())
        if pending:
            self.fight(pending[0])
            raise SegmentYield()
        plan = party_surge_plan(self.party())
        if not plan["ready"]:
            raise ProtocolError("Surge requires the 90% party line from the center save")
        self._lead_species(plan["lead"])
        mon = self.party()[0]
        if mon["hp"] != mon["maxHP"] or mon.get("status") not in (None, "none") or mon.get("pp") != mon.get("maxPP"):
            self.heal_here("VermilionPokecenter")
            plan = party_surge_plan(self.party())
            if not plan["ready"]:
                raise ProtocolError("Surge requires the 90% party line from the center save")
            self._lead_species(plan["lead"])
            # The return Cut and the Surge battle are the next slice.
            if self.config.get("segment") == "brock":
                raise SegmentYield()
            self._enter_surge_gym()
        self._suppress_medicine = True
        self._wild_only = True
        self._allowed_trainer = SURGE
        try:
            if not self.defeated(SURGE):
                try:
                    self.fight(SURGE)
                except ProtocolError as error:
                    if self._path_error(error):
                        raise ProtocolError("no path to Lt. Surge outside the other gym trainers' sight") from error
                    raise
            self._require_thunder_badge()
            self.repeat_trainer(SURGE)
            self.checkpoint("vermilion-surge-badge-tm24")
        finally:
            self._suppress_medicine = False
            self._wild_only = False
            self._allowed_trainer = None

    def _hashed_text(self, relative):
        source = StagedSource(self.build_evidence)
        path = source.build / "Source" / relative
        if not path.is_file():
            raise ProtocolError("missing/changed staged source dependency: " + relative)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != source.manifest.get(relative):
            raise ProtocolError("missing/changed staged source dependency: " + relative)
        return raw.decode("utf-8")

    def _ensure_celadon(self):
        """Load the east road onto this segment. Vermilion phases never call this."""
        self._ensure_vermilion()
        if getattr(self, "_celadon_ready", False):
            return
        source = StagedSource(self.build_evidence)
        known = {entry["id"] for entry in self.map_manifest["maps"].values()}
        missing = (ROCK_TUNNEL_SIDE | LAVENDER_SIDE | CELADON_SIDE) - known
        if missing:
            raise ProtocolError("east center table names a missing map: " + ", ".join(sorted(missing)))
        overlap = east_zone_overlap()
        if overlap:
            raise ProtocolError("center sides overlap: " + ", ".join(sorted(overlap)))
        guards = source.read("data/saffronGuards/guards.json")
        if guards.get("flag") != GUARD_DRINK_FLAG or set(guards.get("drinks") or ()) != set(GUARD_DRINKS):
            raise ProtocolError("Saffron guard drink flag differs")
        policy = source.read("data/celadonServices/policy.json")["policy"]
        drink = next((row for row in policy.get("drinks") or () if row.get("item") == "freshWater"), None)
        if (not isinstance(drink, dict) or drink.get("price") != 200 or drink.get("tm") != "tm13"
                or drink.get("flag") != "EVENT_GOT_TM13"):
            raise ProtocolError("source Fresh Water/TM13 exchange unavailable")
        self._fresh_water = drink
        self.field_moves = source.read("data/fieldMoves.json")
        self._bind_east_sites()
        stock, prices = celadon_mart_stock(self._hashed_text("data/items.lua"))
        plain = [item for item in ("potion", "repel", "pokeBall") if item in stock]
        if plain:
            raise ProtocolError("Celadon 2F stock includes a plain item: " + ", ".join(plain))
        clerk = self.zone("CeladonMart2F") + ":objects:1"
        self.export.setdefault("shops", {})[clerk] = {
            "stock": list(stock), "prices": dict(prices), "sell_prices": {},
        }
        self.summary["celadon_mart"] = {
            "stock": list(stock), "prices": prices,
            "substituted": ["potion", "repel", "pokeBall"],
        }
        added = 0
        for trainer_id, row in load_east_trainer_rows(source).items():
            if trainer_id in self.source_trainers:
                continue
            self.source_trainers[trainer_id] = row
            added += 1
        self.summary["east_trainers"] = added
        owned = len({mon.get("species") for mon in self.party() if isinstance(mon.get("species"), str)})
        plan = flash_plan(self.quantity("hm05"), owned, hm05_threshold(self.vermilion))
        if plan["walk_route2"]:
            raise ProtocolError("HM05 is cheap enough to leave the east road for Route 2")
        self._flash_plan = plan
        opened = self.flag(GUARD_DRINK_FLAG) or self.flag("BIT_GAVE_SAFFRON_GUARDS_DRINK")
        # A drink in the bag is the TM13 exchange, not a gate ticket. The gates
        # stay shut until the source flag is set.
        self._thirsty_gates = not opened
        self.summary["saffron_guards"] = {
            "flag": GUARD_DRINK_FLAG, "open": bool(opened),
            "drinks": {item: self.quantity(item) for item in GUARD_DRINKS},
        }
        self._celadon_ready = True

    def _bind_east_sites(self):
        moves = getattr(self, "field_moves", None)
        tiles = moves.get("tiles") if isinstance(moves, dict) else None
        maps = moves.get("maps") if isinstance(moves, dict) else None
        if not isinstance(tiles, dict) or not isinstance(maps, dict):
            raise ProtocolError("field move export is missing")
        if list(moves.get("dark_maps") or ()) != list(DARK_TUNNELS):
            raise ProtocolError("Rock Tunnel darkness maps differ: " + str(moves.get("dark_maps")))
        sites = []
        for zone_id, tx, ty in EAST_CUT_ORDER:
            body = maps.get(zone_id)
            found = [site for site in (body or {}).get("sites") or []
                     if (site.get("targets") or [{}])[0].get("x") == tx
                     and (site.get("targets") or [{}])[0].get("y") == ty]
            if len(found) != 1:
                raise ProtocolError("east Cut target missing: " + zone_id + " " + str((tx, ty)))
            model = self.models[zone_id]
            cells = []
            for cell in found[0]["cells"]:
                after = tiles.get(cell.get("after"), {}).get("collision")
                if after not in (0, 1):
                    raise ProtocolError("east Cut tile has no collision: " + str(cell.get("after")))
                x = cell["x"] + model.padding
                y = cell["y"]
                if not model.inside((x, y)):
                    raise ProtocolError("east Cut cell is off the map: " + zone_id)
                cells.append({
                    "x": x, "y": y, "source": model.collision[y][x],
                    "after": after, "key": cell["after"],
                })
            sites.append({
                "zone_id": zone_id, "tx": tx, "ty": ty, "cells": cells,
                "target": (tx + model.padding, ty),
            })
        self._east_site_cache = sites
        self._east_open = {}

    def _east_sites(self):
        sites = getattr(self, "_east_site_cache", None)
        if not sites:
            raise ProtocolError("east Cut sites are not loaded")
        return sites

    def _site_key(self, site):
        return (site["zone_id"], site["tx"], site["ty"])

    def _site_is_open(self, site):
        model = self.models[site["zone_id"]]
        return all(model.collision[cell["y"]][cell["x"]] == cell["after"] for cell in site["cells"])

    def _write_site(self, site, kind):
        model = self.models[site["zone_id"]]
        for cell in site["cells"]:
            model.collision[cell["y"]][cell["x"]] = cell[kind]

    def _collision_snapshot(self, sites):
        saved = []
        for site in sites:
            model = self.models[site["zone_id"]]
            for cell in site["cells"]:
                saved.append((model, cell["x"], cell["y"], model.collision[cell["y"]][cell["x"]]))
        return saved

    def _restore_snapshot(self, saved):
        for model, x, y, value in saved or ():
            model.collision[y][x] = value

    def _sync_east_trees(self):
        """Leaving a map reloads its trees. Seal the host cells to match."""
        zone = self.state.get("zone_id")
        opened = getattr(self, "_east_open", None) or {}
        for key, site in list(opened.items()):
            if site["zone_id"] == zone:
                continue
            self._write_site(site, "source")
            del opened[key]
        self._east_open = opened

    def _refresh_cut_maps(self):
        """Trust the live grid when this process is standing on a Cut map."""
        if self.client is None:
            return
        zone = self.state.get("zone_id")
        sites = [site for site in self._east_sites() if site["zone_id"] == zone]
        if not sites:
            return
        self._apply_vermilion_world()
        opened = getattr(self, "_east_open", None)
        if opened is None:
            opened = {}
            self._east_open = opened
        for site in sites:
            if self._site_is_open(site):
                opened[self._site_key(site)] = site

    def _found_route_cells(self, itinerary, target_id, goal, goal_origin):
        """Cells the open-tree route enters, keyed by map.

        Closing one tree and searching again accepts a longer cut. The gym's
        three trees each reach Erika, so that search reports that none of them
        is required and the door stays shut. The route just found names the cut.
        """
        roster = [row for row in self.source_trainers.values()
                  if isinstance(row, dict) and isinstance(row.get("id"), str)]
        blocks = route_blocks(
            self.models, roster, {row["id"] for row in roster}, self._floor_objects())
        start = self.state.get("zone_id")
        npc_cells = set()
        for npc in self.state.get("npcs") or ():
            x, y = npc.get("x"), npc.get("y")
            if type(x) is int and type(y) is int and not isinstance(x, bool) and not isinstance(y, bool):
                npc_cells.add((x, y))
        brock = self.config.get("segment") == "brock"
        current_zone, current_cell = start, self.position()
        legs = []
        for point, _kind, _detail, destination in itinerary:
            legs.append((current_zone, current_cell, {point}, {point}))
            if not (isinstance(destination, tuple) and len(destination) == 2
                    and isinstance(destination[0], str)):
                break
            current_zone, current_cell = destination
        if goal is not None and goal_origin is not None and current_zone == target_id:
            goals = goal if isinstance(goal, set) else {goal}
            legs.append((current_zone, goal_origin, goals, set()))
        entered = {}
        for zone, origin, goals, allow in legs:
            model = self.models.get(zone)
            if model is None:
                raise ProtocolError("route leg map is not loaded: " + str(zone))
            if brock and zone == start:
                occupied = set(npc_cells) | set(blocks.get(zone, ()))
            elif brock:
                occupied = set(blocks.get(zone, ()))
            else:
                occupied = set(npc_cells) if zone == start else set()
            try:
                route = model.path(origin, goals, occupied, allow)
            except ProtocolError as error:
                if self._path_error(error):
                    continue
                raise
            entered.setdefault(zone, set()).update(step.destination for step in route)
        return entered

    def _east_needed_sites(self, target_id, goal=None):
        """Trees the open route steps on, earliest first. None when trees are not the gap."""
        if not getattr(self, "_celadon_ready", False):
            return []
        self._sync_east_trees()
        self._refresh_cut_maps()
        sites = [site for site in self._east_sites() if not self._site_is_open(site)]
        if not sites:
            return []
        snapshot = self._collision_snapshot(sites)
        try:
            for site in sites:
                self._write_site(site, "after")
            if not self._sight_free_reaches(target_id, goal):
                return []
            entered = self._found_route_cells(
                list(self._route_itinerary or []), target_id, goal, self._route_goal_origin)
            needed = []
            for site in sites:
                cells = entered.get(site["zone_id"], ())
                if any(cell["source"] != cell["after"] and (cell["x"], cell["y"]) in cells
                       for cell in site["cells"]):
                    needed.append(site)
            return needed
        finally:
            self._restore_snapshot(snapshot)

    def _preview_east_cuts(self, target_id, goal):
        needed = self._east_needed_sites(target_id, goal)
        if not needed:
            return []
        snapshot = self._collision_snapshot(needed)
        for site in needed:
            self._write_site(site, "after")
        return snapshot

    def _cut_site_for_walk(self, needed, target_id, goal):
        """The closed tree this walk can step through.

        The sight-free route names the shortest cut. From the north side of
        the gym that cut is the south tree, and the Cooltrainer's sight closes
        it. The left tree is the exit the blocked walk can take. A tree on a
        later map waits until this room can be left.
        """
        here = self.state.get("zone_id") if isinstance(getattr(self, "state", None), dict) else None
        if self.config.get("segment") == "brock" and here:
            if getattr(self, "_route_blocks", None) is None and getattr(self, "source_trainers", None):
                self._block_trainers()
            later = [site for site in needed if site.get("zone_id") != here]
            # Opening every tree makes a shorter path step on one. The left
            # corridor is already past the gym trees, so that cut is optional
            # and its far side is another trainer's sight.
            if later and self._opens_route(later, target_id, goal):
                return later[0]
            local = [site for site in self._east_sites()
                     if site["zone_id"] == here and not self._site_is_open(site)]
            for site in local:
                if self._walk_uses_site(site, later, target_id, goal):
                    return site
        on_map = [site for site in needed if site.get("zone_id") == here]
        return on_map[0] if on_map else needed[0]

    def _opens_route(self, sites, target_id, goal):
        snapshot = self._collision_snapshot(sites)
        for site in sites:
            self._write_site(site, "after")
        try:
            try:
                self.route_portal(target_id, goal)
            except ProtocolError as error:
                if self._path_error(error):
                    return False
                raise
            return True
        finally:
            self._restore_snapshot(snapshot)

    def _walk_uses_site(self, site, later, target_id, goal):
        """True when opening this tree puts it on the sight-blocked route.

        Later maps' trees are opened too, so a gym exit can see the Center
        behind the city tree. The snapshot puts every opened tile back.
        """
        opened = [site] + [item for item in later if item.get("zone_id") != site["zone_id"]]
        snapshot = self._collision_snapshot(opened)
        for item in opened:
            self._write_site(item, "after")
        try:
            try:
                self.route_portal(target_id, goal)
            except ProtocolError as error:
                if self._path_error(error):
                    return False
                raise
            itinerary = self._route_itinerary or []
            if not itinerary or self.state.get("zone_id") != site["zone_id"]:
                return False
            point = itinerary[0][0]
            model = self.models[site["zone_id"]]
            route = model.path(self.position(), {point}, self.occupied(), {point})
            cells = {step.destination for step in route}
            return any((cell["x"], cell["y"]) in cells for cell in site["cells"])
        finally:
            self._restore_snapshot(snapshot)

    def _open_east_tree_toward(self, target_id, goal=None):
        if getattr(self, "_cutting_tree", False) or not getattr(self, "_celadon_ready", False):
            return
        needed = self._east_needed_sites(target_id, goal)
        if not needed:
            return
        site = self._cut_site_for_walk(needed, target_id, goal)
        self._cut_east_site(site)
        # Continue reloads this tile too. Step through the tree just cut.
        # The sight-free list still names the city tree first, and that cell
        # is not on this map.
        if self.config.get("segment") == "brock":
            self._step_beyond_cut(site["target"])
            raise SegmentYield()

    def _cut_east_site(self, site):
        """Cut one authored tree and keep the slice on that map."""
        self._cutting_tree = True
        try:
            index = self._cut_user()
            if self.state.get("zone_id") != site["zone_id"]:
                self.travel(site["zone_id"])
            if self.state.get("zone_id") != site["zone_id"]:
                raise ProtocolError("Cut left its map: " + site["zone_id"])
            cell = site["target"]
            self.navigate(set(self.model().approaches(cell)))
            direction = next((name for name, (dx, dy) in DIRECTIONS.items()
                              if (self.position()[0] + dx, self.position()[1] + dy) == cell), None)
            if direction is None:
                raise ProtocolError("no actual adjacent tree pose")
            self.face(direction)
            self.send("press b")
            self.pause_option("POKEMON")
            self.send("press a")
            self.require(root="party")
            self.select("party_ui.selected", index)
            self.send("press a")
            options = sequence(lookup(self.state, "party_ui.menu.options"), "actual field actions")
            if options.count("CUT") != 1:
                raise ProtocolError("actual party field menu lacks CUT")
            self.select("party_ui.menu.selected", options.index("CUT") + 1)
            self.send("press a")
            self.require(root="fieldMove", **{"field_move.phase": "confirm"})
            self.select("field_move.menu.selected", 2)
            self.send("press a")
            self.require(**{"field_move.phase": "announce"})
            count = getattr(self, "_east_cuts", 0) + 1
            self._east_cuts = count
            self.checkpoint("celadon-field-cut-announce-" + str(count))
            self.send("press a", "record celadon-cut-effect-" + str(count) + " 12")
            self.require(root="overworld", **{"field_move.lastResult.ok": True})
            self._apply_vermilion_world()
            if not self._site_is_open(site):
                raise ProtocolError("actual Cut source block differs from declared replacement")
            self._east_open[self._site_key(site)] = site
            self.checkpoint("celadon-field-cut-tree-" + str(count))
        finally:
            self._cutting_tree = False

    def _skip_east_warp(self, model, event):
        """Power Plant, the mart elevator, the 5F door, and thirsty Saffron gates."""
        if not getattr(self, "_celadon_ready", False):
            return False
        source = (getattr(model, "source_data", None) or {}).get("source_map_constant")
        destination = event.get("destination") or {}
        dest = destination.get("map")
        if source == "ROUTE_10" and dest == "POWER_PLANT":
            return True
        if source == "CELADON_CITY" and dest == "CELADON_MART_5F":
            return True
        allowed = MART_STAIRS.get(source)
        if allowed is not None and event.get("source_index") not in allowed:
            return True
        if getattr(self, "_thirsty_gates", False) and dest in THIRSTY_DESTINATIONS:
            return True
        return False

    def _warp_event(self, map_name, index):
        model = self.models[self.zone(map_name)]
        event = next((item for item in model.events["warps"] if item.get("source_index") == index), None)
        if event is None:
            raise ProtocolError("missing source warp " + map_name + ":" + str(index))
        return event

    def _warp_reachable(self, map_name, index):
        event = self._warp_event(map_name, index)
        model = self.models[self.zone(map_name)]
        cell = (event["x"], event["y"])
        try:
            model.path(self.position(), {cell}, self.occupied(), {cell})
        except ProtocolError as error:
            if self._path_error(error):
                return False
            raise
        return True

    def _on_route10_south(self):
        if self.state.get("zone_id") != self.zone("Route10"):
            return False
        return self._warp_reachable("Route10", 3) and not self._warp_reachable("Route10", 2)

    def _past_tunnel(self):
        zone = self.state.get("zone_id")
        if zone in LAVENDER_SIDE or zone in CELADON_SIDE:
            return True
        return self._on_route10_south()

    def _reachable_warp_indexes(self, map_name):
        model = self.models[self.zone(map_name)]
        found = []
        for event in model.events["warps"]:
            cell = (event["x"], event["y"])
            try:
                model.path(self.position(), {cell}, self.occupied(), {cell})
            except ProtocolError as error:
                if self._path_error(error):
                    continue
                raise
            found.append(event.get("source_index"))
        return found

    def _tunnel_1f_blocked(self):
        """Trainers who cover the ladder in this 1F room.

        The goal cell is a warp. Allowing that cell keeps the plan in the room.
        A search that may leave the floor walks back down the stairs instead.
        """
        ladders = {(self._warp_event("RockTunnel1F", index)["x"],
                    self._warp_event("RockTunnel1F", index)["y"]) for index in (5, 7, 3)}
        model = self.models[self.zone("RockTunnel1F")]
        trainers = [row for row in self.source_trainers.values() if row.get("map_id") == model.name]
        defeated = {trainer_id for trainer_id in self.source_trainers if self.defeated(trainer_id)}
        try:
            return plan_required_fights(
                model, self.position(), ladders, trainers, defeated, self._floor_objects(), ladders)
        except ProtocolError as error:
            if str(error).startswith("no trainer opens a path"):
                return []
            raise

    def _tunnel_1f_choice(self, indexes=None):
        """The ladder in this 1F room. North goes down, the middle goes down, south leaves."""
        if indexes is None:
            indexes = self._reachable_warp_indexes("RockTunnel1F")
        indexes = set(indexes)
        if 5 in indexes and not ({6, 7, 3, 8} & indexes):
            return 5
        if 7 in indexes and not ({1, 5, 3, 8} & indexes):
            return 7
        if 3 in indexes and not ({1, 5, 6, 7} & indexes):
            return 3
        return None

    def _b1f_paths(self):
        cached = getattr(self, "_b1f_path_cache", None)
        if cached is not None:
            return cached
        model = self.models[self.zone("RockTunnelB1F")]
        warps = {event["source_index"]: (event["x"], event["y"]) for event in model.events["warps"]}
        allow = set(warps.values())
        path12 = model.path(warps[1], {warps[2]}, set(), allow)
        path34 = model.path(warps[3], {warps[4]}, set(), allow)
        cells12 = {step.destination for step in path12} | {warps[1]}
        cells34 = {step.destination for step in path34} | {warps[3]}
        self._b1f_path_cache = (cells12, cells34, warps)
        return self._b1f_path_cache

    def _b1f_warp(self):
        """Warp 2 on the north ladder path, warp 4 on the south. Closer path wins."""
        cells12, cells34, _warps = self._b1f_paths()
        point = self.position()

        def distance(cells):
            return min(abs(point[0] - cell[0]) + abs(point[1] - cell[1]) for cell in cells)

        left, right = distance(cells12), distance(cells34)
        if left < right:
            return 2
        if right < left:
            return 4
        raise ProtocolError("Rock Tunnel B1F cell is not closer to one ladder path")

    def _walk_to_warp(self, map_name, index, destination_name):
        """Fight one sight blocker, then take this warp. A win ends the slice."""
        dest = self.zone(destination_name)
        if self.state.get("zone_id") == dest:
            return
        zone = self.zone(map_name)
        event = self._warp_event(map_name, index)
        cell = (event["x"], event["y"])
        if self.state.get("zone_id") != zone:
            pending = self._required_fights(zone, {cell})
            if pending:
                self.fight(pending[0])
                raise SegmentYield()
            self._block_trainers()
            self.travel(zone)
        if self.state.get("zone_id") == dest:
            return
        if self.state.get("zone_id") != zone:
            raise ProtocolError("tunnel approach left " + map_name)
        pending = self._required_fights(zone, {cell})
        if pending:
            self.fight(pending[0])
            raise SegmentYield()
        self._block_trainers()
        self.warp(dest, event_id=event["id"])
        if self.state.get("zone_id") != dest:
            raise ProtocolError("tunnel warp did not arrive: " + destination_name)

    def _tunnel_ladder(self):
        zone = self.state.get("zone_id")
        if zone == self.zone("RockTunnel1F"):
            choice = self._tunnel_1f_choice()
            if choice is None:
                # The south stairs are a warp tile. A world search steps back
                # down the arrival ladder and reports no fight. The trainers
                # in this room are the ones who cover the forward ladder.
                pending = self._tunnel_1f_blocked()
                if not pending:
                    raise ProtocolError("Rock Tunnel 1F room has no ladder")
                self.fight(pending[0])
                raise SegmentYield()
            self._walk_to_warp("RockTunnel1F", choice, "Route10" if choice == 3 else "RockTunnelB1F")
            return
        if zone == self.zone("RockTunnelB1F"):
            self._walk_to_warp("RockTunnelB1F", self._b1f_warp(), "RockTunnel1F")
            return
        raise ProtocolError("Rock Tunnel ladder is on another floor")

    def _note_flash(self):
        plan = getattr(self, "_flash_plan", None)
        if plan is None:
            owned = len({mon.get("species") for mon in self.party()})
            plan = flash_plan(self.quantity("hm05"), owned, hm05_threshold(self.vermilion))
            if plan["walk_route2"]:
                raise ProtocolError("HM05 is cheap enough to leave the east road for Route 2")
            self._flash_plan = plan
        recorded = self.summary.get("flash")
        if isinstance(recorded, dict) and recorded.get("darkened") is not None:
            return
        darkened = None
        if self.client is not None and self.state.get("zone_id") in set(DARK_TUNNELS):
            try:
                observed = self.observe("midgame-state")
                field = observed.get("fieldWorld") if isinstance(observed, dict) else None
                if isinstance(field, dict) and "mapPalOffset" in field:
                    darkened = field["mapPalOffset"]
            except ProtocolError:
                darkened = None
        self.summary["flash"] = dict(plan, darkened=darkened, use_flash=False, skipped=True)

    def _phase_route9(self):
        self._ensure_celadon()
        if self.state.get("zone_id") == self.zone("RockTunnelPokecenter"):
            self.heal_here("RockTunnelPokecenter")
            return
        self._clear_path("RockTunnelPokecenter")

    def _rest_tunnel_lead(self):
        """Rest a hurt lead before the next tunnel trainer.

        A Potion reaches 70%, and a grass party still faints him. The bench
        battle then grows until the slice cap. The Center is behind this
        floor, so the healed party is a new slice.
        """
        if self.config.get("segment") != "brock" or getattr(self, "_healing", False):
            return
        active = lookup(self.state, "session.party.active")
        party = self.party()
        if type(active) is not int or not 1 <= active <= len(party):
            active = 1
        mon = party[active - 1]
        if mon.get("hp") == mon.get("maxHP") and mon.get("status") in (None, "none"):
            return
        try:
            name = self._reachable_center_name()
        except ProtocolError as error:
            if not str(error).startswith("no bounded staged source route"):
                raise
            return
        self._healing = True
        try:
            self.heal_here(name)
        finally:
            self._healing = False
        raise SegmentYield()

    def _train_tunnel_bird(self):
        """Catch a Spearow on north Route 10 and grind it until the grass wall is short."""
        family = SPECIES_FAMILY["spearow"]

        def bird():
            matches = [mon for mon in self.party() if mon.get("species") in family]
            if len(matches) > 1:
                raise ProtocolError("tunnel grass plan found more than one Spearow")
            return matches[0] if matches else None

        if bird() is None:
            if len(self.party()) >= 6:
                raise ProtocolError("party is full; cannot catch a Spearow")
            if self.quantity("pokeBall") < 1:
                raise ProtocolError("Poké Balls are required to catch a Spearow")

            def caught():
                return bird() is not None and not self.capture_pending

            self._grass_until(
                caught, capture=True, center="RockTunnelPokecenter",
                species="spearow", grass_maps=("Route10",))
        self._lead_species("spearow")
        self._flee_species = frozenset(("voltorb",))

        def cover_faint():
            party = self.party()
            active = lookup(self.state, "session.party.active")
            if type(active) is not int:
                active = 1
            for index, mon in enumerate(party, 1):
                if index != active and mon.get("species") in SQUIRTLE_LINE and mon.get("hp", 0) > 0:
                    return index
            return next((index for index, mon in enumerate(party, 1)
                         if index != active and mon.get("hp", 0) > 0), None)

        self.choose_forced_switch = cover_faint
        try:
            def trained():
                if bird() is None:
                    raise ProtocolError("tunnel bird left the party")
                # Wartortle covers Voltorb, then Spearow has to lead the next step.
                if self.party()[0].get("species") not in family:
                    self._lead_species("spearow")
                if self.party()[0].get("species") not in family:
                    raise ProtocolError("grind lead left the front of the party")
                current = party_tunnel_grass_plan(self.party())
                self.summary["tunnel_grass"] = current
                return current["ready"]

            self._grass_until(
                trained, capture=False, center="RockTunnelPokecenter",
                species="spearow", grass_maps=("Route10",),
                medicine=True, heal_any=True)
        finally:
            self._flee_species = None
            self.choose_forced_switch = None
        self.heal_here("RockTunnelPokecenter")
        self._lead_species("wartortle")
        raise SegmentYield()

    def _prepare_tunnel_counter(self):
        """Leave the grass wall until a Fearow can end it inside one slice.

        Warp 2 is the only exit from that B1F room and it requires this trainer.
        The north door is the other way out. The grind yields before the fight.
        """
        if self.config.get("segment") != "brock" or self.defeated(GRASS_WALL):
            return
        plan = party_tunnel_grass_plan(self.party())
        self.summary["tunnel_grass"] = plan
        if plan["ready"]:
            return
        zone = self.state.get("zone_id")
        if zone == self.zone("RockTunnelB1F"):
            self._block_trainers()
            self._walk_to_warp("RockTunnelB1F", 1, "RockTunnel1F")
            raise SegmentYield()
        if zone == self.zone("RockTunnel1F"):
            self._walk_to_warp("RockTunnel1F", 1, "Route10")
        if self.state.get("zone_id") in set(DARK_TUNNELS):
            raise ProtocolError("tunnel grass counter is still underground")
        self._train_tunnel_bird()

    def _face_grass_wall(self, trainer_id):
        """Wartortle leads the walk. Only this trainer sends the bird in."""
        if trainer_id != GRASS_WALL:
            return None
        plan = party_tunnel_grass_plan(self.party())
        self.summary["tunnel_grass"] = plan
        if not plan.get("ready"):
            raise ProtocolError("Rock Tunnel grass wall is not a short fight")
        return self._lead_species(plan["lead"])

    def _phase_rock_tunnel(self):
        self._ensure_celadon()
        self._note_flash()
        # Route 9 saves on arrival, before the nurse. The next slice is this
        # phase, still inside the Center, with the party that walked here.
        if self.state.get("zone_id") == self.zone("RockTunnelPokecenter"):
            self.heal_here("RockTunnelPokecenter")
        if self._past_tunnel():
            self.heal_here("LavenderPokecenter")
            return
        # A hurt party, or no bird yet, must not walk back onto the grass wall.
        self._prepare_tunnel_counter()
        if self.state.get("zone_id") not in set(DARK_TUNNELS):
            self._rest_tunnel_lead()
            self._walk_to_warp("Route10", 2, "RockTunnel1F")
            self._note_flash()
            if self.config.get("segment") == "brock":
                raise SegmentYield()
        while not self._past_tunnel():
            # A wild battle sends party slot 1. The grind left Spearow there,
            # and Rock Tunnel Geodude is rock. Wartortle has to occupy slot 1.
            if self.config.get("segment") == "brock":
                water = next((mon for mon in self.party()
                              if mon.get("species") in SQUIRTLE_LINE and mon.get("hp", 0) > 0), None)
                if water is not None and self.party()[0].get("species") not in SQUIRTLE_LINE:
                    self._lead_species(water["species"])
            self._rest_tunnel_lead()
            self._tunnel_ladder()
        self.heal_here("LavenderPokecenter")

    def _phase_lavender(self):
        # The tower, the Cubone house, and the name rater are not on this road.
        self._ensure_celadon()
        if self.state.get("zone_id") != self.zone("LavenderPokecenter"):
            self.heal_here("LavenderPokecenter")

    def _phase_celadon_road(self):
        self._ensure_celadon()
        self._clear_path("CeladonPokecenter")

    def _phase_celadon_center(self):
        self._ensure_celadon()
        self.heal_here("CeladonPokecenter")

    def _squirtle_index(self):
        family = FAMILIES[self.starter]
        matches = [i for i, mon in enumerate(self.party(), 1) if mon.get("species") in family]
        if len(matches) != 1:
            raise ProtocolError("equipment preparation requires exactly one earned Squirtle-family starter")
        return matches[0]

    def _background(self, stable):
        event = next((item for item in self.model().events.get("background_events", [])
                      if item.get("id") == stable), None)
        if event is None:
            raise ProtocolError("source background interaction missing: " + stable)
        approaches = self.model().approaches((event["x"], event["y"]))
        self.navigate(set(approaches))
        facing = approaches.get(self.position())
        if facing is None:
            raise ProtocolError("no adjacent source background pose: " + stable)
        self.face(facing)
        self.send("press a", "wait 2")
        self.drain()

    def _celadon_menu(self, stable, choices, background=False):
        self.celadon_choices = list(choices)
        try:
            if background:
                self._background(stable)
            else:
                self.interact(source_id=stable)
            if self.celadon_choices:
                raise ProtocolError("Celadon service ended before its fixed UI choices: " + stable)
        finally:
            self.celadon_choices = []

    def _buy_fresh_water(self):
        drink = self._fresh_water
        if self.quantity("freshWater") >= 1 or self.flag(drink["flag"]):
            return
        if self.inventory()["money"] < drink["price"]:
            raise ProtocolError("earned money cannot afford Fresh Water")
        before = self.quantity("freshWater")
        money = self.inventory()["money"]
        self._celadon_menu(
            "pokered:CELADON_MART_ROOF:background_events:1",
            ["FRESH WATER  ¥" + str(drink["price"])], background=True)
        if self.quantity("freshWater") != before + 1 or self.inventory()["money"] != money - drink["price"]:
            raise ProtocolError("actual Fresh Water purchase did not conserve money/items")

    def _exchange_fresh_water(self):
        drink = self._fresh_water
        if self.flag(drink["flag"]):
            return
        if self.quantity("freshWater") < 1:
            raise ProtocolError("Fresh Water is missing before the TM13 exchange")
        before_water = self.quantity("freshWater")
        before_tm = self.quantity("tm13")
        money = self.inventory()["money"]
        self._celadon_menu(sid("CELADON_MART_ROOF", 2), ["YES", "FRESH WATER"])
        if (not self.flag(drink["flag"]) or self.quantity("freshWater") != before_water - 1
                or self.quantity("tm13") != before_tm + 1 or self.inventory()["money"] != money):
            raise ProtocolError("actual Fresh Water exchange did not grant exactly TM13")

    def _teach_ice_beam(self):
        index = self._squirtle_index()
        mon = self.party()[index - 1]
        if "iceBeam" in (mon.get("moves") or []):
            return index
        if self.quantity("tm13") < 1:
            raise ProtocolError("earned rooftop TM13 missing")
        quantity = self.quantity("tm13")
        before_moves = list(mon.get("moves") or [])
        replace = next((slot for slot, key in enumerate(before_moves) if key not in HM_SLOTS), None)
        if replace is None:
            raise ProtocolError("no replaceable Ice Beam slot")
        expected = list(before_moves)
        expected[replace] = "iceBeam"
        self.send("press b")
        self.pause_option("ITEM")
        self.send("press a")
        self.require(root="bag", **{"bag.phase": "list"})
        selected = next((i for i, slot in enumerate(self.inventory()["slots"], 1) if slot["id"] == "tm13"), None)
        if selected is None:
            raise ProtocolError("earned rooftop TM13 missing from Bag")
        self.select("bag.selected", selected)
        self.send("press a")
        self.require(**{"bag.phase": "actions"})
        self.select("bag.menu.selected", 1)
        self.send("press a")
        self.require(root="party")
        self.select("party_ui.selected", index)
        self.send("press a")
        self.require(root="learning")
        for _ in range(160):
            if self.state.get("root") != "learning":
                break
            if lookup(self.state, "learning.input_blocked"):
                self.send("wait 2")
                continue
            phase = lookup(self.state, "learning.phase")
            if phase == "message":
                if lookup(self.state, "learning.dialog_ready"):
                    self.send("press a")
                else:
                    self.send("wait 3")
            elif phase == "ask":
                self.select("learning.selected", 1)
                self.send("press a")
            elif phase == "replace":
                known = sequence(lookup(self.state, "learning.known_moves"), "known moves")
                slot = next((i for i, move in enumerate(known, 1) if move["key"] not in HM_SLOTS), None)
                if slot is None:
                    raise ProtocolError("no replaceable Ice Beam slot")
                self.select("learning.selected", slot)
                self.send("press a")
            elif phase == "confirm":
                self.select("learning.selected", 1)
                self.send("press a")
            elif phase == "idle":
                self.send("wait 2")
            else:
                raise ProtocolError("unexpected Teaching phase: " + str(phase))
        else:
            raise ProtocolError("Teaching input bound exhausted")
        after = self.party()[index - 1]
        if list(after.get("moves") or []) != expected or self.quantity("tm13") != quantity:
            raise ProtocolError("actual Ice Beam teaching consumed TM13 or replaced a different slot")
        self.send("press b")
        self.require(root="overworld")
        self.checkpoint("celadon-ice-beam")
        return index

    def _buy_reserved(self, clerk, item, target, reserve):
        self.require_shop_stock(clerk, item)
        price = self.export["shops"][clerk]["prices"][item]
        have = self.quantity(item)
        if have >= target:
            return 0
        room = max(0, self.inventory()["money"] - reserve) // price
        count = min(target - have, room)
        if count <= 0:
            return 0
        self.buy_item(clerk, item, count, price)
        return count

    def _phase_celadon_mart(self):
        self._ensure_celadon()
        index = self._squirtle_index()
        drink = self._fresh_water
        if not (self.flag(drink["flag"]) and "iceBeam" in (self.party()[index - 1].get("moves") or [])):
            self.travel(self.zone("CeladonMartRoof"))
            self._buy_fresh_water()
            self._exchange_fresh_water()
            self._teach_ice_beam()
        zone = self.zone("CeladonMart2F")
        clerk = zone + ":objects:1"
        self.travel(zone)
        bought = {}
        for item, target, reserve in MART_STATUS:
            bought[item] = self._buy_reserved(clerk, item, target, reserve)
            if self.quantity(item) < 1:
                raise ProtocolError("wallet cannot stock " + item)
        for item, target, reserve in MART_OPTIONAL:
            bought[item] = self._buy_reserved(clerk, item, target, reserve)
        note = self.summary.setdefault("celadon_mart", {})
        note["bought"] = bought
        note["money"] = self.inventory()["money"]

    def _phase_erika_prep(self):
        self._ensure_celadon()
        plan = party_erika_plan(self.party())
        self.summary["erika_plan"] = plan
        if plan.get("teach") == "iceBeam":
            mon = self.party()[self._squirtle_index() - 1]
            if "iceBeam" not in (mon.get("moves") or []):
                raise ProtocolError("Erika grind requires Ice Beam on the Squirtle line before the grass")
        if plan["ready"]:
            self._lead_species(plan["lead"])
            return
        species = plan["grind_species"]
        family = SPECIES_FAMILY.get(species, (species,))
        self._lead_species(species)
        self._clear_path("Route7")

        def trained():
            lead = self.party()[0]
            if lead.get("species") not in family:
                raise ProtocolError("grind lead left the front of the party")
            current = party_erika_plan(self.party())
            self.summary["erika_plan"] = current
            return current["ready"]

        self._grass_until(
            trained, capture=False, center="CeladonPokecenter",
            species=species, grass_maps=("Route7",))

    def _erika_goals(self):
        model = self.models[self.zone("CeladonGym")]
        event = next(item for item in model.events["objects"] if item["id"] == ERIKA)
        return set(model.approaches((event["x"], event["y"])))

    def _require_rainbow_badge(self):
        if (not all(self.flag(flag) for flag in ("BADGE_RAINBOW", "EVENT_BEAT_ERIKA", "EVENT_GOT_TM21"))
                or self.quantity("tm21") < 1):
            raise ProtocolError("actual Erika win/badge/TM21 transaction missing")

    def _phase_erika(self):
        self._ensure_celadon()
        if self.defeated(ERIKA):
            self._require_rainbow_badge()
            self.checkpoint("celadon-erika-badge-tm21")
            return
        # A gym fight that leaves the lead under 70% walks out to the Center.
        # The city tree reseals on that save. The next slice is outside, and
        # returning to the gym first cuts the tree the other way.
        if self.config.get("segment") == "brock" and self.prepare_lead():
            raise SegmentYield()
        # Ice Beam spent on the gym trainers is still short at full HP.
        # Leaving for the Center cuts a tree. The next slice has to finish
        # that visit before it walks back in and cuts the tree the other way.
        if self.config.get("segment") == "brock" and self._lead_pp_short():
            self._healing = True
            try:
                self.heal_here("CeladonPokecenter")
            finally:
                self._healing = False
            raise SegmentYield()
        if self.state.get("zone_id") != self.zone("CeladonGym"):
            self._clear_path("CeladonGym")
            if self.config.get("segment") == "brock":
                raise SegmentYield()
        pending = self._required_fights(self.zone("CeladonGym"), self._erika_goals())
        if pending:
            self.fight(pending[0])
            raise SegmentYield()
        plan = party_erika_plan(self.party())
        self.summary["erika_plan"] = plan
        if not plan["ready"]:
            raise ProtocolError("Erika requires the 90% party line from the center save")
        if plan.get("teach") == "iceBeam":
            raise ProtocolError("Erika grind requires Ice Beam on the Squirtle line before the grass")
        self._lead_species(plan["lead"])
        mon = self.party()[0]
        if mon["hp"] != mon["maxHP"] or mon.get("status") not in (None, "none") or mon.get("pp") != mon.get("maxPP"):
            self.heal_here("CeladonPokecenter")
            plan = party_erika_plan(self.party())
            self.summary["erika_plan"] = plan
            if not plan["ready"]:
                raise ProtocolError("Erika requires the 90% party line from the center save")
            self._lead_species(plan["lead"])
            if self.config.get("segment") == "brock":
                raise SegmentYield()
        self._suppress_medicine = True
        self._wild_only = True
        self._allowed_trainer = ERIKA
        try:
            if not self.defeated(ERIKA):
                try:
                    self.fight(ERIKA)
                except ProtocolError as error:
                    if self._path_error(error):
                        raise ProtocolError("no path to Erika outside the other gym trainers' sight") from error
                    raise
            self._require_rainbow_badge()
            self.repeat_trainer(ERIKA)
            self.checkpoint("celadon-erika-badge-tm21")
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
        # Safari, the elevator, and field travel answer before the story-choice
        # return. A Fly destination menu is not on this route.
        self._note_safari_battle()
        root = self.state.get("root")
        if root == "safariPassage":
            return self._advance_safari_passage()
        if root == "safariBattle":
            return self._advance_safari_battle()
        if root == "fieldTravel":
            return self._advance_field_travel()
        if root == "event" and lookup(self.state, "event.menu.active") is True:
            phase = lookup(self.state, "event.phase")
            options = sequence(lookup(self.state, "event.menu.options"), "event menu options")
            if phase in {"hideout-floor", "silph-floor"}:
                choice = getattr(self, "floor_choice", None)
                if choice is None or options.count(choice) != 1:
                    raise ProtocolError("unplanned actual elevator menu: " + str(options))
                self.select("event.menu.selected", options.index(choice) + 1)
                self.send("press a")
                return True
            event_id = lookup(self.state, "event.id")
            choice = getattr(self, "event_choices", {}).get(event_id)
            if choice is not None:
                if options.count(choice) != 1:
                    raise ProtocolError("source service menu differs: " + str(event_id) + ": " + str(options))
                self.select("event.menu.selected", options.index(choice) + 1)
                self.send("press a")
                return True
        # The roof machine is celadon-menu, not the YES/NO story choice.
        if self.state.get("root") == "event" and lookup(self.state, "event.phase") == "celadon-menu":
            options = sequence(lookup(self.state, "event.menu.options"), "Celadon menu options")
            choices = getattr(self, "celadon_choices", None)
            if not choices:
                raise ProtocolError("unplanned Celadon menu: " + str(options))
            choice = choices.pop(0)
            if options.count(choice) != 1:
                raise ProtocolError("fixed Celadon choice absent: " + choice + ": " + str(options))
            self.select("event.menu.selected", options.index(choice) + 1)
            self.send("press a")
            return True
        if self.state.get("root") != "event" or lookup(self.state, "event.phase") != "story-choice":
            return False
        event_id = lookup(self.state, "event.id")
        if event_id not in {BILL, NUGGET, CAPTAIN, SURGE, *(row[0] for row in FOSSILS.values())}:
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
        landing = self._project_hideout_lift(model, event)
        if landing is not None:
            return landing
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
                if self._skip_east_warp(model, event):
                    continue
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
        self._route_itinerary = None
        self._route_goal_origin = None
        # A leg that names both ends searches only that leg. Unioning it with
        # the east road blows the 2048-node cap. An empty extra keeps today's
        # east-road search. A start outside the leg falls through to that road.
        extra = getattr(self, "_corridor_extra", None) or set()
        if extra and start[0] in extra and target_id in extra:
            bounded = extra
        elif (getattr(self, "_celadon_ready", False) and target_id in EAST_CORRIDOR
              and start[0] in EAST_CORRIDOR):
            bounded = EAST_CORRIDOR
        else:
            bounded = None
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
                    # The walker keeps every other warp as a wall. A tunnel
                    # door is the goal, so that one tile has to be enterable.
                    allow = set(goal) & model.warps if goal is not None else ()
                    extra = len(model.path(origin, goal, occupied, allow)) if goal is not None else 0
                    self._route_steps = cost + extra
                    self._route_itinerary = list(itinerary)
                    self._route_goal_origin = origin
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
                    if bounded is not None:
                        if kind == "warp":
                            destination = self.project_warp(model, detail)
                        else:
                            destination = detail[1]
                        if (not isinstance(destination, tuple) or len(destination) != 2
                                or destination[0] not in bounded):
                            continue
                        path = model.path(origin, {point}, occupied, {point})
                    else:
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
        self._open_vermilion_tree_toward(target_id, goal)
        self._open_east_tree_toward(target_id, goal)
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
        # The Scope ghost and the Route 12 Snorlax are scripted wilds. Ordinary
        # wilds still run. Brock's battle records the win; this class's battle
        # requires a trainer receipt.
        expected = getattr(self, "scripted_wild", None)
        enemy = lookup(self.state, "battle.enemy")
        if (expected and isinstance(enemy, dict)
                and enemy.get("species") == expected.get("species")
                and enemy.get("level") == expected.get("level")):
            return BrockJourney.battle(self, "source-" + expected["species"], expected="win")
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
        zone, origin = self.state["zone_id"], self.position()
        try:
            super().step(step)
        except ProtocolError as error:
            # A story trigger can walk the player off the tile that started it.
            if intended and str(error).startswith("source-valid") and self.defeated(intended):
                return
            # A wandering NPC can enter the cell during the step. Wait and replan.
            block = lookup(self.state, "player.lastTraversalBlock")
            if (getattr(step, "kind", None) == "walk"
                    and str(error).startswith("source-valid walk failed:")
                    and self.state.get("zone_id") == zone and self.position() == origin
                    and block == {"kind": "npc", "id": "occupied-next-cell"}):
                key = (zone, origin, step.destination)
                previous, count = getattr(self, "npc_step_retry", (None, 0))
                count = count + 1 if previous == key else 1
                self.npc_step_retry = (key, count)
                if count <= 24:
                    self.summary.setdefault("npc_step_waits", []).append({
                        "zone": zone, "origin": origin, "target": step.destination, "retry": count,
                    })
                    self.send("wait 8")
                    return
            raise
        self.npc_step_retry = (None, 0)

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
        key = {NUGGET: "nugget", BRIDGE_RIVAL: "cerulean", THIEF: "thief"}.get(trainer_id)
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
        if engaging and trainer_id != GRASS_WALL:
            # Opening the party menu twice, Wartortle then the bird, makes the
            # second B miss pause. The wall only swaps the bird into slot 1.
            self._lead_past_surge()
        if engaging:
            self._face_grass_wall(trainer_id)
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

    def _lead_pp_short(self):
        """True when the front mon is missing move PP. HP can already be full."""
        if self.config.get("segment") != "brock" or getattr(self, "_healing", False):
            return False
        party = self.party()
        if not party:
            return False
        mon = party[0]
        pp, maximum = mon.get("pp"), mon.get("maxPP")
        return isinstance(pp, dict) and isinstance(maximum, dict) and pp != maximum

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
        # A Potion does not cure poison. The bag antidote does, which is the
        # same field cure the early route already uses. Status that remains
        # walks to the Center even when HP is already at 70%.
        if mon.get("status") in {"poison", "badPoison"} and self.quantity("antidote") > 0:
            self.medicine("antidote")
            mon = self.party()[active - 1]
        choice = field_heal_choice(mon["hp"], mon["maxHP"], self.quantity("potion"))
        if choice is not None and choice[0] == "potion":
            for _ in range(choice[1]):
                self.medicine("potion")
            mon = self.party()[active - 1]
            if not lead_ready(mon["hp"], mon["maxHP"]):
                raise ProtocolError("field potion left the lead under 70%")
            if mon.get("status") in (None, "none") or mon.get("hp", 0) <= 0:
                return False
            choice = ("center",)
        elif choice is None and mon.get("status") not in (None, "none") and mon.get("hp", 0) > 0:
            choice = ("center",)
        if choice is None:
            return False
        # A sight line or a resealed Cut can hide every Center. The fight that
        # opens one is this slice; stopping here leaves the paralyzed lead stuck.
        try:
            name = self._reachable_center_name()
        except ProtocolError as error:
            if not str(error).startswith("no bounded staged source route"):
                raise
            return False
        self._healing = True
        try:
            self.heal_here(name)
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
        # A set leg names one Center. Falling through to Vermilion searches
        # maps the leg deliberately left out.
        extra = getattr(self, "_corridor_extra", None) or set()
        fallback = () if extra else (
            "VermilionPokecenter", "CeruleanPokecenter", "MtMoonPokecenter",
            "RockTunnelPokecenter", "LavenderPokecenter", "CeladonPokecenter",
        )
        names = (preferred,) + tuple(name for name in fallback if name != preferred)
        failure = None
        for name in names:
            zone = self.zone(name)
            # Continue reloads Cut tiles. The Center west of Route 9 is behind
            # the tree the last slice already walked through.
            snapshot = self._preview_east_cuts(zone, None) if getattr(self, "_celadon_ready", False) else []
            try:
                self.route_portal(zone)
            except ProtocolError as error:
                if not str(error).startswith("no bounded staged source route"):
                    raise
                failure = error
                continue
            else:
                return name
            finally:
                if snapshot:
                    self._restore_snapshot(snapshot)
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
                # save on an empty street has no actor inside the frame. No
                # actor record raises before the visible-pixel check. A walker
                # clipped by the frame matches the pixels that are on screen
                # and then fails the 32-pixel count. Erika's source sprite is
                # SPRITE_SILPH_WORKER_F, which the first-world packages do not
                # carry, so a gym save has no pose witness either. The menu
                # save is the panel. A real pose mismatch still stops.
                text = str(error)
                blue = text.startswith("unqualified source pose policy: SPRITE_BLUE ")
                missing = text.startswith("missing first-world source sprite: ")
                empty = text in {
                    "Brock world capture lacks visible source actors",
                    "no actual source poses qualified in first-world PNG",
                    "moving source actor is not sufficiently visible for exact pose proof",
                }
                if kind != "world" or not (blue or empty or missing):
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
        # Field A can open the hidden PC a few frames later. Another A would
        # confirm a menu that text is about to show, so the wait stays neutral.
        if lookup(self.state, "event.id") != PC and self.state.get("root") == "overworld":
            self.send("wait 12")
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


from tools.harness.fuchsia_journey import install as _install_fuchsia
_install_fuchsia(CeruleanJourney)
