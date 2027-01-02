"""Fuchsia road for the Brock menu-save segment.

The Rainbow Badge save continues through the Game Corner, the Rocket Hideout,
Pokemon Tower, the Route 12 Snorlax, Routes 13-15, the Safari Zone, the Warden,
and Koga. Each fight menu-saves. Koga's own save is the Soul Badge.

Shipped Source stays frozen. This module does not import cerulean at load time.
"""

import copy
import hashlib
import json
from pathlib import Path

from tools.harness.brock_journey import BrockJourney, SegmentYield
from tools.harness.journeys import DIRECTIONS, lookup
from tools.harness.parcel_journey import sequence
from tools.harness.protocol import ProtocolError

SCENARIOS = Path(__file__).with_name("scenarios") / "midgame"
ANTIDOTE_TARGET = 10
ROPE_TARGET = 1
WALLET_RESERVE = 2000
HIDEOUT_FLOORS = ("ROCKET_HIDEOUT_B1F", "ROCKET_HIDEOUT_B2F", "ROCKET_HIDEOUT_B4F")

CELADON_LEG = (
    "CeladonCity", "CeladonGym", "CeladonPokecenter",
    "CeladonMart1F", "CeladonMart2F", "GameCorner",
)
HIDEOUT_LEG = CELADON_LEG + (
    "RocketHideoutB1F", "RocketHideoutB2F", "RocketHideoutB3F",
    "RocketHideoutB4F", "RocketHideoutElevator",
)
TOWER_LEG = (
    "LavenderTown", "LavenderPokecenter", "LavenderMart",
    "PokemonTower1F", "PokemonTower2F", "PokemonTower3F", "PokemonTower4F",
    "PokemonTower5F", "PokemonTower6F", "PokemonTower7F", "MrFujisHouse",
)
ROAD_LEG = (
    "LavenderTown", "LavenderPokecenter",
    "Route12", "Route12Gate1F", "Route12Gate2F",
    "Route13", "Route14", "Route15", "Route15Gate1F", "Route15Gate2F",
    "FuchsiaCity", "FuchsiaPokecenter",
)
SAFARI_LEG = (
    "FuchsiaCity", "FuchsiaPokecenter", "SafariZoneGate",
    "SafariZoneCenter", "SafariZoneEast", "SafariZoneNorth",
    "SafariZoneWest", "SafariZoneSecretHouse",
)
SAFARI_LABELS = ("center-east", "east-north", "north-west", "teeth", "secret-house")
STRENGTH_LEG = (
    "FuchsiaCity", "FuchsiaPokecenter", "WardensHouse", "FuchsiaGoodRodHouse",
)
KOGA_LEG = (
    "FuchsiaCity", "FuchsiaPokecenter", "FuchsiaGym",
    "Route15", "Route15Gate1F", "Route15Gate2F",
)
KOGA_SHOP_LEG = (
    "FuchsiaCity", "FuchsiaPokecenter", "FuchsiaMart", "WardensHouse",
)
KOGA_MART = (
    ("superPotion", 10),
    ("fullHeal", 5),
    ("superRepel", 5),
)
# Source hides the actor when the flag is true. A beaten trainer otherwise
# keeps the tile he stood on, which seals the poster, the tower, and Route 12.
DEPARTED_ACTORS = (
    ("pokered:GAME_CORNER:objects:11", "ROCKET_HIDEOUT_SCENE_V1_GUARD_LEFT"),
    ("pokered:POKEMON_TOWER_2F:objects:1", "POKEMON_TOWER_RIVAL_V1_LEFT"),
    ("pokered:POKEMON_TOWER_7F:objects:1", "POKEMON_TOWER_ROCKET_V1_LEFT_1"),
    ("pokered:POKEMON_TOWER_7F:objects:2", "POKEMON_TOWER_ROCKET_V1_LEFT_2"),
    ("pokered:POKEMON_TOWER_7F:objects:3", "POKEMON_TOWER_ROCKET_V1_LEFT_3"),
    ("pokered:POKEMON_TOWER_7F:objects:4", "EVENT_RESCUED_MR_FUJI"),
    ("pokered:ROUTE_12:objects:1", "EVENT_BEAT_ROUTE12_SNORLAX"),
    ("pokered:ROUTE_16:objects:7", "EVENT_BEAT_ROUTE16_SNORLAX"),
)


def _sid(constant, index):
    return "pokered:" + constant + ":objects:" + str(index)


def _cj():
    import tools.harness.cerulean_journey as cerulean
    return cerulean


def _phase_game_corner(self):
    self._ensure_fuchsia()
    self._set_leg(CELADON_LEG)
    if self._zone_in(HIDEOUT_LEG[6:]):
        return
    self._stock_antidotes()
    self._enter_hideout()


def _phase_hideout_key(self):
    self._ensure_fuchsia()
    self._set_leg(HIDEOUT_LEG)
    rocket = _sid("ROCKET_HIDEOUT_B4F", 4)
    if self.quantity("liftKey") >= 1 and self.defeated(rocket):
        return
    self._reach_b4f_stairs()
    if not self.defeated(rocket):
        self._yield_fight(rocket)
    if not self.flag("EVENT_ROCKET_DROPPED_LIFT_KEY"):
        self._visit_event(rocket)
    if not self.flag("EVENT_ROCKET_DROPPED_LIFT_KEY"):
        raise ProtocolError("actual defeated Rocket did not drop Lift Key")
    self._pickup(_sid("ROCKET_HIDEOUT_B4F", 9), "liftKey")


def _phase_hideout_giovanni(self):
    self._ensure_fuchsia()
    self._set_leg(HIDEOUT_LEG)
    giovanni = _sid("ROCKET_HIDEOUT_B4F", 1)
    if self.quantity("silphScope") >= 1 and self.defeated(giovanni):
        return
    # The stairwell that holds the Lift Key does not connect to the east
    # room. The cabin lands there. Both Rockets unlock Giovanni's door, and
    # that door is applied the next time B4F loads.
    pending = [trainer for trainer in (_sid("ROCKET_HIDEOUT_B4F", 2), _sid("ROCKET_HIDEOUT_B4F", 3))
               if not self.defeated(trainer)]
    if pending and not self._b4f_reaches(pending[0]):
        self._reach_elevator()
        self._ride_hideout_floor("B4F")
    for trainer in pending:
        if not self.defeated(trainer):
            self._yield_fight(trainer)
    if not self.defeated(giovanni):
        # The guard door is applied when B4F loads. Re-enter before Giovanni.
        if self.state.get("zone_id") != self.zone("RocketHideoutElevator"):
            self.warp(self.zone("RocketHideoutElevator"))
        self._exit_hideout_lift("RocketHideoutB4F")
        self._yield_fight(giovanni)
    self._pickup(_sid("ROCKET_HIDEOUT_B4F", 8), "silphScope")


def _phase_hideout_exit(self):
    self._ensure_fuchsia()
    self._set_leg(HIDEOUT_LEG)
    if (self.quantity("silphScope") != 1
            or not all(self.defeated(_sid("ROCKET_HIDEOUT_B4F", index)) for index in (1, 2, 3))):
        raise ProtocolError("Hideout exit requires earned Scope and confirmed Giovanni/guard victories")
    if self._zone_in(CELADON_LEG):
        self.heal_here("CeladonPokecenter")
        self._store_unused()
        return
    b4 = self.zone("RocketHideoutB4F")
    cabin = self.zone("RocketHideoutElevator")
    if self.state.get("zone_id") in {b4, cabin}:
        self._ride_hideout_floor("B2F")
    if self.state.get("zone_id") == self.zone("RocketHideoutB3F"):
        self._fixed_hideout(2, "RocketHideoutB2F")
    if self.state.get("zone_id") == self.zone("RocketHideoutB2F"):
        self._fixed_hideout(4, "RocketHideoutB2F")
        self._fixed_warp(1, (26, 8))
        self.require(zone_id=self.zone("RocketHideoutB1F"), **{"player.x": 23, "player.y": 3})
    if self.state.get("zone_id") == self.zone("RocketHideoutB1F"):
        self._source_waypoint(22, 3)
        self._fixed_warp(2, (22, 2))
        self.require(zone_id=self.zone("GameCorner"), **{"player.x": 17, "player.y": 5})
    self.heal_here("CeladonPokecenter")
    self._store_unused()


def _phase_tower_rival(self):
    self._ensure_fuchsia()
    self._bind_tower_rival()
    self._set_leg(TOWER_LEG[:6])
    rival = _sid("POKEMON_TOWER_2F", 1)
    if self.defeated(rival):
        return
    self._heal_if_hurt("LavenderPokecenter")
    self._stock_lavender()
    if self._tower_floor() is None:
        self.travel(self.zone("PokemonTower1F"))
    self._ensure_tower_floor(2)
    self._require_event(rival)
    self._yield_fight(rival)


def _phase_tower_ghost(self):
    self._ensure_fuchsia()
    self._set_leg(TOWER_LEG[:9])
    if self.flag("EVENT_BEAT_GHOST_MAROWAK"):
        return
    self._ensure_tower_floor(6)
    # Two Channelers watch the only walk from the stair to the Rare Candy.
    candy = _sid("POKEMON_TOWER_6F", 4)
    if self.quantity("rareCandy") < 1 and not self.flag("PICKUP:" + candy):
        event = next(item for item in self.model().events["objects"] if item.get("id") == candy)
        self._fight_blocking(self.model().approaches((event["x"], event["y"])))
    self._pickup(candy, "rareCandy")
    # The north approach only continues south once the candy tile is floor.
    self._block_trainers()
    ghost = self._tower_scenes()["ghost"]
    pad = self.model().padding
    self._fight_blocking({(10 + pad, 15)})
    self.scripted_wild = {"species": ghost["species"], "level": ghost["level"]}
    try:
        self._source_waypoint(10, 15)
        # The trigger is walkable. face() needs a blocked press.
        self.send("press down", "wait 10")
        self.drain()
    finally:
        self.scripted_wild = None
    if not self.flag("EVENT_BEAT_GHOST_MAROWAK"):
        raise ProtocolError("unavailable/unconfirmed actual Scope ghost victory")
    raise SegmentYield()


def _phase_tower_flute(self):
    self._ensure_fuchsia()
    self._set_leg(TOWER_LEG)
    if self.flag("EVENT_GOT_POKE_FLUTE") and self.quantity("pokeFlute") >= 1 and self.flag("EVENT_RESCUED_MR_FUJI"):
        self._heal_if_hurt("LavenderPokecenter")
        self._stock_lavender()
        return
    self._ensure_tower_floor(7)
    for index, point in ((1, (9, 12)), (2, (12, 10)), (3, (9, 8))):
        trainer = _sid("POKEMON_TOWER_7F", index)
        flag = "POKEMON_TOWER_ROCKET_V1_LEFT_" + str(index)
        if self.defeated(trainer):
            if not self.flag(flag):
                raise ProtocolError("actual Tower Rocket departure incomplete")
            continue
        self._source_waypoint(*point)
        self._yield_fight(trainer)
    self._visit_event(_sid("POKEMON_TOWER_7F", 4))
    self.require(zone_id=self.zone("MrFujisHouse"))
    self._pickup(_sid("MR_FUJIS_HOUSE", 5), "pokeFlute", "EVENT_GOT_POKE_FLUTE")
    if not self.flag("EVENT_RESCUED_MR_FUJI"):
        raise ProtocolError("actual Fuji rescue missing")
    self._heal_if_hurt("LavenderPokecenter")
    self._stock_lavender()


def _phase_snorlax(self):
    self._ensure_fuchsia()
    self._set_leg(ROAD_LEG[:5])
    if self.flag("EVENT_BEAT_ROUTE12_SNORLAX"):
        return
    self._heal_if_hurt("LavenderPokecenter")
    self._stock_lavender()
    self._wake_route12()


def _phase_fuchsia_road(self):
    self._ensure_fuchsia()
    self._set_leg(ROAD_LEG)
    if self._zone_in(("FuchsiaCity", "FuchsiaPokecenter")):
        self.heal_here("FuchsiaPokecenter")
        return
    self._enter_route14()
    self._finish_to_fuchsia()


def _phase_safari(self):
    self._ensure_fuchsia()
    self._set_leg(SAFARI_LEG)
    inside = self._inside_safari()
    if self.quantity("hm03") >= 1 and self.flag("EVENT_GOT_HM03") and not inside:
        return
    if not inside and self.quantity("escapeRope") < 1:
        raise ProtocolError("Safari requires the earned Lavender Escape Rope before admission")
    if not inside:
        self._safari_admit()
    self._safari_legs()
    if self.quantity("goldTeeth") < 1:
        self._pickup(_sid("SAFARI_ZONE_WEST", 4), "goldTeeth")
    if not self._safari_leg_done("secret-house"):
        if self._slice_due() and self._at_safari_start("secret-house"):
            raise SegmentYield()
        self._fixed_leg("safari-fixed-routes.json", "secret-house")
    self._pickup(_sid("SAFARI_ZONE_SECRET_HOUSE", 1), "hm03", "EVENT_GOT_HM03")
    safari = self._safari_observation()
    if not safari.get("surfReceived") or not safari.get("teethFound"):
        raise ProtocolError("actual source HM03/Gold Teeth rewards absent")
    if self.state.get("zone_id") != self.zone("SafariZoneWest"):
        self.warp(self.zone("SafariZoneWest"))
    before_rope = self.quantity("escapeRope")
    money = self.inventory()["money"]
    self._use_item("escapeRope")
    exited = self._safari_observation()
    if (self.quantity("escapeRope") != before_rope - 1 or exited.get("active")
            or exited.get("balls") != 0 or self.inventory()["money"] != money):
        raise ProtocolError("actual source Forest Escape Rope did not exit Safari atomically")
    self.summary["safari_exit"] = {"kind": "escapeRope", "resources": exited}
    self.heal_here("FuchsiaPokecenter")


def _phase_strength(self):
    self._ensure_fuchsia()
    self._set_leg(STRENGTH_LEG)
    candy = "PICKUP:" + _sid("WARDENS_HOUSE", 2)

    def knows(move):
        return any(mon.get("species") == "blastoise" and move in (mon.get("moves") or [])
                   for mon in self.party())

    # Field Surf is refused until the Soul Badge. Save the machines once.
    pending = (
        self.quantity("hm04") < 1 or not self.flag("EVENT_GOT_HM04") or self.quantity("goldTeeth") != 0
        or not knows("strength") or not knows("surf") or not self.flag(candy)
    )
    if self.quantity("hm04") < 1:
        self._event_offer(_sid("WARDENS_HOUSE", 1))
    if not self.flag("EVENT_GOT_HM04") or self.quantity("hm04") < 1 or self.quantity("goldTeeth") != 0:
        raise ProtocolError("actual Gold Teeth/Strength transaction unavailable/incomplete")
    # Level 42 Skull Bash took Bubble's slot. Surf still replaces Water Gun.
    self._teach_machine("hm04", "strength", "blastoise", "skullBash")
    self._push_boulder()
    self._teach_machine("hm03", "surf", "blastoise", "waterGun")
    if self.flag("BADGE_SOUL"):
        self._pond_surf()
        return
    if pending:
        raise SegmentYield()


def koga_mart_purchase_commands(index, count):
    """Presses that buy `count` of the row `index` downs from the cursor.

    The caller sends the list as one command. A lone press while the mart
    list is open takes a full party snapshot, and that malloc sits until the
    host times out. The last press closes the shop first.
    """
    if type(index) is not int or index < 0 or type(count) is not int or count < 1:
        raise ProtocolError("fuchsia mart purchase needs a stock row and a count")
    commands = ["press down"] * index
    commands.append("press a")
    commands.extend(["press up"] * (count - 1))
    commands.extend(["press a", "press a", "press a", "press b", "press b"])
    return commands


def _koga_stock(self):
    return {
        "superPotion": self.quantity("superPotion"),
        "potion": self.quantity("potion"),
        "fullHeal": self.quantity("fullHeal"),
        "antidote": self.quantity("antidote"),
    }


def _stock_koga(self):
    """Fuchsia mart: about 10 Super Potions, 5 Full Heals, and Super Repels.

    The mart does not sell a plain Repel or an Antidote. The bag already
    holds both. A purchase menu-saves at the Center before the gym table.
    """
    if all(self.quantity(item) >= target for item, target in KOGA_MART):
        return
    self._set_leg(KOGA_SHOP_LEG)
    clerk = self._inject_mart("FuchsiaMart", "fuchsiaMartClerkText")
    self.travel(self.zone("FuchsiaMart"))
    bought = 0
    for item, target in KOGA_MART:
        bought += self._buy_koga_reserved(clerk, item, target, WALLET_RESERVE)
    self.travel(self.zone("FuchsiaPokecenter"))
    if bought:
        raise SegmentYield()


def _buy_koga_item(self, clerk, item, count, unit_price):
    """Buy from the open Fuchsia list without a second full snapshot."""
    self.require_shop_stock(clerk, item)
    stock = list(self.export["shops"][clerk]["stock"])
    if item not in stock:
        raise ProtocolError("required item absent from actual source stock")
    before = self.inventory()["money"]
    quantity = self.quantity(item)
    if before < unit_price * count:
        raise ProtocolError("observed money cannot fund requested source shop recovery")
    if self.state.get("root") != "shop":
        self.interact(source_id=clerk)
    self.require(root="shop", **{"shop.phase": "mode"})
    self.select("shop.menu.selected", 1)
    # This is the one full snapshot of the open list. It names the cursor.
    self.send("press a")
    self.require(**{"shop.phase": "browse"})
    current = lookup(self.state, "shop.item")
    if current != stock[0]:
        raise ProtocolError("fuchsia mart cursor is not the source first item: " + str(current))
    commands = koga_mart_purchase_commands(stock.index(item), count)
    self.send(*commands)
    self.drain()
    if self.state.get("root") != "overworld":
        raise ProtocolError("fuchsia mart purchase did not return to the shop floor")
    if self.quantity(item) != quantity + count or self.inventory()["money"] != before - unit_price * count:
        raise ProtocolError("shop purchase not reflected atomically")


def _buy_koga_reserved(self, clerk, item, target, reserve):
    self.require_shop_stock(clerk, item)
    price = self.export["shops"][clerk]["prices"][item]
    have = self.quantity(item)
    if have >= target:
        return 0
    room = max(0, self.inventory()["money"] - reserve) // price
    count = min(target - have, room)
    if count <= 0:
        return 0
    _buy_koga_item(self, clerk, item, count, price)
    return count


def _lead_full(self):
    """True when the lead has full HP, no status, and full PP."""
    mon = self.party()[0]
    return (
        mon["hp"] == mon["maxHP"]
        and mon.get("status") in (None, "none")
        and mon.get("pp") == mon.get("maxPP")
    )


def _enter_route15_east(self):
    """The west road ends at the gate. The grass is on the far side.

    warps:2 is the west door. Gate warps:4 comes back out on the east door.
    Neither step is a trainer.
    """
    route = self.zone("Route15")
    if self.state.get("zone_id") != route:
        raise ProtocolError("Route 15 grass is past the gate")
    if self.position()[0] > 10:
        return
    self.warp(self.zone("Route15Gate1F"), event_id=route + ":warps:2")
    self.warp(route, event_id=self.zone("Route15Gate1F") + ":warps:4")


def _phase_koga_prep(self):
    self._ensure_fuchsia()
    self._stock_koga()
    self._set_leg(KOGA_LEG)
    cerulean = _cj()
    plan = cerulean.party_koga_plan(self.party(), self._koga_stock())
    self.summary["koga_plan"] = plan
    self._planned_lead = plan["lead"]
    if plan["ready"]:
        self._lead_species(plan["lead"])
        return
    species = plan["grind_species"]
    family = cerulean.SPECIES_FAMILY.get(species, (species,))
    self._lead_species(species)

    def trained():
        lead = self.party()[0]
        if lead.get("species") not in family:
            raise ProtocolError("grind lead left the front of the party")
        current = cerulean.party_koga_plan(self.party(), self._koga_stock())
        self.summary["koga_plan"] = current
        self._planned_lead = current["lead"]
        return current["ready"]

    self._grass_until(
        trained, capture=False, center="FuchsiaPokecenter",
        species=species, grass_maps=("Route15",))


def _seal_soul_badge(self):
    """The pond is legal only after Koga. Surf without the badge stays in the party.

    The shore leaves through the Good Rod House. The gym leg omits that door,
    so the Center heal stays on the strength leg that still names the house.
    """
    self._require_soul_badge()
    self._set_leg(STRENGTH_LEG)
    self._pond_surf()
    self.heal_here("FuchsiaPokecenter")
    self._set_leg(KOGA_LEG[:3])
    self.checkpoint("fuchsia-koga-badge-tm06")


def _phase_koga(self):
    self._ensure_fuchsia()
    self._set_leg(KOGA_LEG[:3])
    cerulean = _cj()
    if self.defeated(cerulean.KOGA):
        self._seal_soul_badge()
        return
    self._stock_koga()
    self._set_leg(KOGA_LEG[:3])
    pending = self._required_fights(self.zone("FuchsiaGym"), self._koga_goals())
    if pending:
        if not self._lead_full():
            self.heal_here("FuchsiaPokecenter")
            raise SegmentYield()
        self._yield_fight(pending[0])
    plan = cerulean.party_koga_plan(self.party(), self._koga_stock())
    self.summary["koga_plan"] = plan
    self._planned_lead = plan["lead"]
    if not plan["ready"]:
        raise ProtocolError("Koga requires the 90% party line from the center save")
    self._lead_species(plan["lead"])
    if not self._lead_full():
        self.heal_here("FuchsiaPokecenter")
        plan = cerulean.party_koga_plan(self.party(), self._koga_stock())
        self.summary["koga_plan"] = plan
        self._planned_lead = plan["lead"]
        if not plan["ready"]:
            raise ProtocolError("Koga requires the 90% party line from the center save")
        self._lead_species(plan["lead"])
        raise SegmentYield()
    self._wild_only = True
    self._allowed_trainer = cerulean.KOGA
    try:
        if not self.defeated(cerulean.KOGA):
            try:
                self.fight(cerulean.KOGA)
            except ProtocolError as error:
                if self._path_error(error):
                    raise ProtocolError("no path to Koga outside the other gym trainers' sight") from error
                raise
        self.repeat_trainer(cerulean.KOGA)
        self._seal_soul_badge()
    finally:
        self._wild_only = False
        self._allowed_trainer = None


def _ensure_fuchsia(self):
    """Load hideout, tower, road, and Fuchsia trainers onto this segment."""
    self._ensure_celadon()
    if getattr(self, "_fuchsia_ready", False):
        return
    cerulean = _cj()
    known = {entry["id"] for entry in self.map_manifest["maps"].values()}
    missing = (cerulean.HIDEOUT_SIDE | cerulean.ROAD_SIDE | cerulean.FUCHSIA_SIDE) - known
    if missing:
        raise ProtocolError("fuchsia center table names a missing map: " + ", ".join(sorted(missing)))
    overlap = cerulean.east_zone_overlap()
    if overlap:
        raise ProtocolError("center sides overlap: " + ", ".join(sorted(overlap)))
    source = cerulean.StagedSource(self.build_evidence)
    added = 0
    for trainer_id, row in cerulean.load_east_trainer_rows(source, cerulean.FUCHSIA_TRAINER_MAPS).items():
        if trainer_id in self.source_trainers:
            continue
        self.source_trainers[trainer_id] = row
        added += 1
    self.summary["fuchsia_trainers"] = added
    self._inject_mart("LavenderMart", "lavenderMartClerkText")
    self._bind_tower_rival()
    self._fuchsia_ready = True


def _set_leg(self, names):
    """Search only this leg when both ends are on it. An empty extra keeps the east road."""
    self._corridor_extra = {self.zone(name) for name in names}


def _zone_in(self, names):
    return self.state.get("zone_id") in {self.zone(name) for name in names}


def _yield_fight(self, trainer_id):
    if self.defeated(trainer_id):
        return
    self.fight(trainer_id)
    raise SegmentYield()


def _fight_blocking(self, goals):
    """A trainer whose sight covers the only walk is a planned fight."""
    for trainer in self._required_fights(self.state.get("zone_id"), set(goals)):
        self._yield_fight(trainer)


def _heal_if_hurt(self, name):
    hurt = any(
        mon["hp"] != mon["maxHP"] or mon.get("status") not in (None, "none") or mon.get("pp") != mon.get("maxPP")
        for mon in self.party())
    if hurt:
        self.heal_here(name)


def _stock_antidotes(self):
    if self.quantity("antidote") >= ANTIDOTE_TARGET:
        return
    zone = self.zone("CeladonMart2F")
    self.travel(zone)
    self._buy_reserved(zone + ":objects:1", "antidote", ANTIDOTE_TARGET, WALLET_RESERVE)


def _stock_lavender(self):
    need_antidote = self.quantity("antidote") < ANTIDOTE_TARGET
    need_rope = self.quantity("escapeRope") < ROPE_TARGET
    if not need_antidote and not need_rope:
        return
    clerk = self._inject_mart("LavenderMart", "lavenderMartClerkText")
    self.travel(self.zone("LavenderMart"))
    if need_antidote:
        self._buy_reserved(clerk, "antidote", ANTIDOTE_TARGET, WALLET_RESERVE)
    if need_rope:
        self._buy_reserved(clerk, "escapeRope", ROPE_TARGET, WALLET_RESERVE)
    if self.quantity("escapeRope") < ROPE_TARGET:
        raise ProtocolError("wallet cannot stock an Escape Rope")


def _inject_mart(self, map_name, key):
    """Prefer the owner shop. items.lua fills the clerk only when that row is absent."""
    zone = self.zone(map_name)
    self._ensure_owner_map(zone)
    clerk = zone + ":objects:1"
    shops = self.export.setdefault("shops", {})
    shop = shops.get(clerk)
    if isinstance(shop, dict) and shop.get("stock") and isinstance(shop.get("prices"), dict):
        return clerk
    stock, prices = _cj().mart_clerk_stock(self._hashed_text("data/items.lua"), key)
    shops[clerk] = {"stock": list(stock), "prices": dict(prices), "sell_prices": {}}
    return clerk


def _enter_hideout(self):
    if self._zone_in(HIDEOUT_LEG[6:]):
        return
    guard = _sid("GAME_CORNER", 11)
    if not self.defeated(guard):
        self._yield_fight(guard)
    if not self.flag("ROCKET_HIDEOUT_SCENE_V1_GUARD_LEFT"):
        self._visit_event(guard)
    if self.state.get("zone_id") != self.zone("RocketHideoutB1F"):
        self._background("pokered:GAME_CORNER:background_events:1")
        self.warp(self.zone("RocketHideoutB1F"), "pokered:GAME_CORNER:warps:3")


def _warp_cells(self, event_id):
    event = next((item for item in self.model().events["warps"] if item.get("id") == event_id), None)
    if event is None:
        raise ProtocolError("fixed source warp is absent: " + event_id)
    return {(event["x"], event["y"])}


def _cells_reachable(self, goals):
    if self.state.get("zone_id") != self.zone("RocketHideoutB4F"):
        return False
    try:
        self.model().path(self.position(), set(goals), self.occupied(), allow_warps=set(goals))
    except ProtocolError as error:
        if not str(error).startswith("no source-valid"):
            raise
        return False
    return True


def _b4f_reaches(self, trainer_id):
    """True when this B4F tile can walk up to that Rocket."""
    if self.state.get("zone_id") != self.zone("RocketHideoutB4F"):
        return False
    model = self.model()
    event = next((item for item in model.events["objects"] if item.get("id") == trainer_id), None)
    if event is None:
        raise ProtocolError("hideout rocket is absent: " + trainer_id)
    return self._cells_reachable(set(model.approaches((event["x"], event["y"]))))


def _reach_b4f_stairs(self):
    b4 = self.zone("RocketHideoutB4F")
    if self.state.get("zone_id") == b4:
        return
    self._enter_hideout()
    if self.state.get("zone_id") == self.zone("RocketHideoutB1F"):
        self.warp(self.zone("RocketHideoutB2F"), "pokered:ROCKET_HIDEOUT_B1F:warps:1")
    if self.state.get("zone_id") == self.zone("RocketHideoutB2F"):
        self._fixed_hideout(0, "RocketHideoutB3F")
    if self.state.get("zone_id") == self.zone("RocketHideoutB3F"):
        self._fixed_hideout(1, "RocketHideoutB4F")
    self.require(zone_id=b4)


def _reach_elevator(self):
    cabin = self.zone("RocketHideoutElevator")
    if self.state.get("zone_id") == cabin:
        return
    if self.state.get("zone_id") == self.zone("RocketHideoutB4F"):
        # The west stairwell cannot see the cabin. Leave by the stairs.
        if not self._b4f_reaches(_sid("ROCKET_HIDEOUT_B4F", 2)) and not self._cells_reachable(
                self._warp_cells("pokered:ROCKET_HIDEOUT_B4F:warps:2")
                | self._warp_cells("pokered:ROCKET_HIDEOUT_B4F:warps:3")):
            self.warp(self.zone("RocketHideoutB3F"), "pokered:ROCKET_HIDEOUT_B4F:warps:1")
        else:
            self.warp(cabin)
            self.require(zone_id=cabin)
            return
    if not self._zone_in(("RocketHideoutB1F", "RocketHideoutB2F", "RocketHideoutB3F")):
        self._enter_hideout()
    if self.state.get("zone_id") == self.zone("RocketHideoutB1F"):
        self.warp(self.zone("RocketHideoutB2F"), "pokered:ROCKET_HIDEOUT_B1F:warps:1")
    if self.state.get("zone_id") == self.zone("RocketHideoutB3F"):
        self._fixed_hideout(2, "RocketHideoutB2F")
    if self.state.get("zone_id") == self.zone("RocketHideoutB2F"):
        self._fixed_hideout(3, "RocketHideoutElevator")
    self.require(zone_id=cabin)


def _ride_hideout_floor(self, floor):
    name = "RocketHideout" + floor
    if self.state.get("zone_id") == self.zone(name):
        return
    if self.state.get("zone_id") != self.zone("RocketHideoutElevator"):
        self._reach_elevator()
    self.floor_choice = floor
    try:
        self._background("pokered:ROCKET_HIDEOUT_ELEVATOR:background_events:1")
    finally:
        self.floor_choice = None
    self._exit_hideout_lift(name)


def _exit_hideout_lift(self, destination):
    self.require(zone_id=self.zone("RocketHideoutElevator"))
    # Step off an exit tile before the selected floor's warp.
    self._source_waypoint(2, 2)
    self.navigate((2 + self.model().padding, 1), transition=self.zone(destination))
    self.require(zone_id=self.zone(destination))


def _tower_floor(self):
    zone = self.state.get("zone_id")
    for floor in range(1, 8):
        if zone == self.zone("PokemonTower%dF" % floor):
            return floor
    return None


def _ensure_tower_floor(self, floor):
    if self._tower_floor() == floor:
        return
    if self._tower_floor() is None:
        self.travel(self.zone("PokemonTower1F"))
    while self._tower_floor() is not None and self._tower_floor() < floor:
        current = self._tower_floor()
        target = self.zone("PokemonTower%dF" % (current + 1))
        pending = self._required_fights(target)
        if pending:
            self._yield_fight(pending[0])
        self.warp(target)
    if self._tower_floor() != floor:
        raise ProtocolError("tower floor is not reachable: " + str(floor))


def _tower_scenes(self):
    return _cj().StagedSource(self.build_evidence).read("data/towerStory/scenes.json")["scenes"]


def _rival_class(source):
    """OPP_RIVAL2 from the content cache. The journey image drops trainers.json."""
    digest = None
    for index in range(1, 8):
        relative = "data/contentCache/package-%d-trainers-rival_classes.json" % index
        records = source.read(relative).get("records")
        found = records.get("OPP_RIVAL2") if isinstance(records, dict) else None
        if not isinstance(found, str) or len(found) != 64:
            raise ProtocolError("tower rival class package is missing: " + relative)
        if digest is None:
            digest = found
        elif found != digest:
            raise ProtocolError("tower rival class packages disagree")
    chunk_rel = "data/contentCache/chunks-v2/%s/%s.json" % (digest[:2], digest)
    path = source.build / "Source" / chunk_rel
    raw = path.read_bytes() if path.is_file() else b""
    if not raw or hashlib.sha256(raw).hexdigest() != source.manifest.get(chunk_rel):
        raise ProtocolError("tower rival class chunk is missing")
    classes = json.loads(raw)
    if classes.get("name") != "RIVAL2" or type(classes.get("base_money")) is not int:
        raise ProtocolError("tower rival class chunk is missing")
    return classes


def _bind_tower_rival(self):
    """Tower Blue is the starter's OPP_RIVAL2 party, not a content-cache trainer row."""
    cerulean = _cj()
    source = cerulean.StagedSource(self.build_evidence)
    scene = source.read("data/towerStory/scenes.json")["scenes"]["rival"]
    classes = _rival_class(source)
    indices = scene.get("rival_party_indices")
    parties = classes.get("parties")
    if not isinstance(indices, dict) or not isinstance(parties, list):
        raise ProtocolError("tower rival party index is missing")
    selected = {}
    for starter, lua_index in indices.items():
        if type(lua_index) is not int or isinstance(lua_index, bool) or not 1 <= lua_index <= len(parties):
            raise ProtocolError("tower rival party index is missing: " + str(starter))
        row = parties[lua_index - 1]
        party = row.get("party") if isinstance(row, dict) else None
        if not isinstance(party, list) or not party:
            raise ProtocolError("tower rival party is empty: " + str(starter))
        level = party[-1].get("level")
        if type(level) is not int or isinstance(level, bool):
            raise ProtocolError("tower rival party level is missing: " + str(starter))
        selected[starter] = {
            "party": copy.deepcopy(party),
            "payout": classes["base_money"] * level,
        }
    origin = scene.get("origin") or {}
    definition = {
        "id": scene["id"],
        "map_id": "pokered:POKEMON_TOWER_2F",
        "name": "BLUE",
        "sprite_source": "SPRITE_BLUE",
        "sight": 0,
        "talk_only": True,
        "x": origin.get("x"),
        "y": origin.get("y"),
        "source_flag": "EVENT_BEAT_POKEMON_TOWER_RIVAL",
        "rival_parties": selected,
    }
    self.source_trainers[scene["id"]] = cerulean.anne_rival_row(definition, self.starter)


def _wake_route12(self):
    if self.flag("EVENT_BEAT_ROUTE12_SNORLAX"):
        return
    self._open_walk("Route12", 10, 61)
    self._require_event(_sid("ROUTE_12", 1))
    self.scripted_wild = {"species": "snorlax", "level": 30}
    try:
        self._use_item("pokeFlute")
    finally:
        self.scripted_wild = None
    if not self.flag("EVENT_BEAT_ROUTE12_SNORLAX"):
        raise ProtocolError("actual source Snorlax battle did not remove blocker")
    raise SegmentYield()


def _open_walk(self, map_name, x, y):
    zone = self.zone(map_name)
    goal = (x + self.models[zone].padding, y)
    pending = self._required_fights(zone, {goal})
    if pending:
        self._yield_fight(pending[0])
    if self.state.get("zone_id") != zone or self.position() != goal:
        self.travel(zone, {goal})


def _enter_route14(self):
    later = ("Route14", "Route15", "Route15Gate1F", "Route15Gate2F", "FuchsiaCity", "FuchsiaPokecenter")
    if self._zone_in(later):
        return
    self._open_walk("Route13", 0, 10)
    if self.state.get("zone_id") != self.zone("Route14"):
        self.cross("left", self.zone("Route14"), (19, 10))


def _finish_to_fuchsia(self):
    if self._zone_in(("FuchsiaCity", "FuchsiaPokecenter")):
        self.heal_here("FuchsiaPokecenter")
        return
    if self.state.get("zone_id") == self.zone("Route14"):
        self._open_walk("Route14", 0, 44)
        self.cross("left", self.zone("Route15"), (59, 8))
    route15 = self.zone("Route15")
    if self.state.get("zone_id") == route15 and self.position()[0] > 10:
        self.warp(self.zone("Route15Gate1F"), event_id=route15 + ":warps:4")
    if self.state.get("zone_id") == self.zone("Route15Gate1F"):
        self.warp(route15, event_id=self.zone("Route15Gate1F") + ":warps:2")
    if self.state.get("zone_id") == route15:
        self._source_waypoint(0, 8)
        self.cross("left", self.zone("FuchsiaCity"), (39, 16))
    self.heal_here("FuchsiaPokecenter")


def _inside_safari(self):
    return self._zone_in((
        "SafariZoneCenter", "SafariZoneEast", "SafariZoneNorth",
        "SafariZoneWest", "SafariZoneSecretHouse",
    ))


def _safari_admit(self):
    gate = _sid("SAFARI_ZONE_GATE", 1)
    self._require_event(gate)
    self.travel(self.zone("SafariZoneGate"))
    money = self.inventory()["money"]
    self.event_choices = {gate: "YES"}
    try:
        self._source_waypoint(4, 3)
        self.send("press up", "wait 2")
        self.await_value("event.id", gate)
        self.drain()
    finally:
        self.event_choices = {}
    admitted = self._safari_observation()
    receipt = admitted.get("lastPassage") or {}
    if (receipt.get("kind") != "admission" or receipt.get("ok") is not True
            or receipt.get("moneyBefore") != money or receipt.get("moneyAfter") != money - 500
            or self.inventory()["money"] != money - 500 or admitted.get("active") is not True
            or admitted.get("steps") != 499 or admitted.get("balls") != 30):
        raise ProtocolError("actual Safari admission did not commit fee 500 and source 499/30")
    self.require(
        zone_id=self.zone("SafariZoneCenter"),
        **{"player.x": 15 + self.model().padding, "player.y": 24})
    self.summary["safari_admission"] = copy.deepcopy(receipt)


def _safari_rank(self):
    order = (
        "SafariZoneCenter", "SafariZoneEast", "SafariZoneNorth",
        "SafariZoneWest", "SafariZoneSecretHouse",
    )
    zone = self.state.get("zone_id")
    for index, name in enumerate(order):
        if zone == self.zone(name):
            return index
    return None


def _safari_leg_done(self, label):
    rank = self._safari_rank()
    if label == "center-east":
        return rank is not None and rank > 0
    if label == "east-north":
        return rank is not None and rank > 1
    if label == "north-west":
        return rank is not None and rank > 2
    if label == "teeth":
        if self.quantity("goldTeeth") >= 1 or rank == 4:
            return True
        if rank != 3:
            return False
        route = _route_json("safari-fixed-routes.json", "teeth")
        end = route["steps"][-1]["to"]
        padding = self.model().padding
        return self.position() == (end[0] + padding, end[1])
    if label == "secret-house":
        return rank == 4
    raise ProtocolError("unknown safari leg: " + str(label))


def _at_safari_start(self, label):
    route = _route_json("safari-fixed-routes.json", label)
    if self.state.get("zone_id") != self.zone(route["map"]):
        return False
    padding = self.model().padding
    return self.position() == (route["start"][0] + padding, route["start"][1])


def _safari_legs(self):
    for label in ("center-east", "east-north", "north-west", "teeth"):
        if self._safari_leg_done(label):
            continue
        if self._slice_due() and self._at_safari_start(label):
            raise SegmentYield()
        self._fixed_leg("safari-fixed-routes.json", label)
        # One zone of Safari battles is a slice. The next Continue is the
        # following leg, which _safari_leg_done already treats as finished.
        raise SegmentYield()


def _route_json(filename, label):
    path = SCENARIOS / filename
    data = json.loads(path.read_bytes())
    routes = data["routes"]
    route = routes[label] if isinstance(routes, dict) else routes[label]
    return route


def _remember_script(self, filename, label):
    path = SCENARIOS / filename
    self.summary.setdefault("fixed_scripts", []).append({
        "script": filename, "route": label,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    })


def _fixed_hideout(self, index, destination):
    path = SCENARIOS / "hideout-fixed-routes.json"
    route = json.loads(path.read_bytes())["routes"][index]
    dest = self.zone(destination)
    steps = route["steps"]
    goal = tuple(route["goal"])
    if self.state.get("zone_id") == dest and destination != route["map"]:
        return
    if destination == route["map"] and self.state.get("zone_id") == dest and self.position() == goal:
        return
    if self.state.get("zone_id") != self.zone(route["map"]):
        raise ProtocolError("fixed Hideout entry differs: " + str(self.position()))
    begin = _hideout_begin(steps, self.position())
    if begin is None:
        raise ProtocolError("fixed Hideout entry differs: " + str(self.position()))
    if begin >= len(steps):
        if self.state.get("zone_id") == dest:
            return
        if destination == route["map"]:
            return
        self._play_direction(steps[-1]["direction"])
        self.require(zone_id=dest)
        return
    self._remember_script("hideout-fixed-routes.json", index)
    for number in range(begin, len(steps)):
        step = steps[number]
        if self.position() != tuple(step["from_cell"]):
            raise ProtocolError("fixed Hideout script lost source approach: " + str(step))
        self._play_direction(step["direction"])
        if (number == len(steps) - 1 and destination != route["map"]
                and self.state.get("zone_id") == dest):
            break
        expected = tuple(step.get("stop_cell", step["to_cell"]))
        if self.position() != expected:
            raise ProtocolError("actual source walk/spinner did not reach fixed stop: " + str(expected))
    self.require(zone_id=dest)


def _hideout_begin(steps, pos):
    for index, step in enumerate(steps):
        if tuple(step["from_cell"]) == pos:
            return index
    for index, step in enumerate(steps):
        if tuple(step.get("stop_cell", step["to_cell"])) == pos:
            return index + 1
    return None


def _fixed_leg(self, filename, label):
    route = _route_json(filename, label)
    if self.state.get("zone_id") != self.zone(route["map"]):
        destination = route.get("destination")
        if destination and self.state.get("zone_id") == self.zone(destination):
            return
        raise ProtocolError("fixed script entry differs: " + label + ":" + str(self.position()))
    padding = self.model().padding
    steps = route["steps"]
    start = (route["start"][0] + padding, route["start"][1])
    begin = _safari_begin(steps, start, self.position(), padding)
    destination = route.get("destination")
    dest = self.zone(destination) if destination else None
    last = (steps[-1]["to"][0] + padding, steps[-1]["to"][1])
    if begin is None:
        raise ProtocolError("fixed script entry differs: " + label + ":" + str(self.position()))
    if begin >= len(steps):
        if dest is not None and self.state.get("zone_id") == dest:
            return
        if dest is None and self.position() == last:
            return
        if dest is None:
            return
        self._play_direction(steps[-1]["direction"], steps[-1].get("kind"))
        self.require(zone_id=dest)
        return
    self._remember_script(filename, label)
    cursor = start
    landed = []
    for step in steps:
        landing = (step["to"][0] + padding, step["to"][1])
        landed.append((cursor, landing))
        cursor = landing
    for number in range(begin, len(steps)):
        origin, landing = landed[number]
        step = steps[number]
        if self.position() != origin:
            raise ProtocolError("fixed source script step failed: " + label + ":" + str(step))
        self._play_direction(step["direction"], step.get("kind"))
        if number == len(steps) - 1 and dest is not None and self.state.get("zone_id") == dest:
            break
        if self.position() != landing:
            raise ProtocolError("fixed source script step failed: " + label + ":" + str(step))
    if dest is not None:
        self.require(zone_id=dest)


def _safari_begin(steps, start, pos, padding):
    cursor = start
    origins = []
    landings = []
    for step in steps:
        landing = (step["to"][0] + padding, step["to"][1])
        origins.append(cursor)
        landings.append(landing)
        cursor = landing
    for index, origin in enumerate(origins):
        if origin == pos:
            return index
    for index, landing in enumerate(landings):
        if landing == pos:
            return index + 1
    return None


def _play_direction(self, direction, kind="walk"):
    wait = "18" if kind == "ledge" else "10"
    self.send("press " + direction, "wait " + wait)
    self.drain()


def _fixed_warp(self, index, approach=None):
    event = next((item for item in self.model().events["warps"] if item["source_index"] == index), None)
    if event is None:
        raise ProtocolError("fixed source warp is absent: " + str(index))
    target, position = self.warp_projection(event)
    point = (event["x"], event["y"])
    if approach is None:
        raise ProtocolError("fixed warp approach is not adjacent")
    approach = (approach[0] + self.model().padding, approach[1])
    direction = next((name for name, (dx, dy) in DIRECTIONS.items()
                      if (approach[0] + dx, approach[1] + dy) == point), None)
    if direction is None:
        raise ProtocolError("fixed warp approach is not adjacent")
    self.navigate(approach)
    self.send("press " + direction, "wait 15")
    self.drain()
    self.require(zone_id=target, **{"player.x": position[0], "player.y": position[1]})


def _source_waypoint(self, x, y):
    self.navigate((x + self.model().padding, y))


def _ensure_owner_map(self, zone):
    """One lazy owner read. This does not turn on the midgame send hook."""
    if not hasattr(self, "owner_maps"):
        self.owner_maps = set()
        self.registered_events = {}
    model = self.models.get(zone)
    source = getattr(model, "source_data", None)
    if not isinstance(source, dict) or source.get("name") in self.owner_maps:
        return
    owners = self.observe("midgame-owners:" + source["name"])
    if owners.get("valid") is not True or owners.get("map_name") != source["name"]:
        raise ProtocolError("actual bounded map owner observation differs")
    self.registered_events.update(self._owner_mapping(owners.get("registered_events")))
    shops = self._owner_mapping(owners.get("shops"))
    self.export.setdefault("shops", {}).update(shops)
    if isinstance(getattr(self, "vermilion", None), dict):
        self.vermilion.setdefault("shops", {}).update(shops)
    trainers = self._owner_mapping(owners.get("trainers"))
    for stable, row in trainers.items():
        if stable not in self.source_trainers:
            self.source_trainers[stable] = row
    self.owner_maps.add(source["name"])


def _owner_mapping(self, value):
    if value == [] or value is None:
        return {}
    if not isinstance(value, dict):
        raise ProtocolError("actual owner map must be a mapping")
    return value


def _require_event(self, stable):
    self._ensure_owner_map(stable.rsplit(":", 2)[0])
    if self.registered_events.get(stable) is not True:
        raise ProtocolError("unavailable gameplay event; root must integrate owner: " + stable)


def _visit_event(self, event, stop_phase=None):
    self._require_event(event)
    self.travel(event.rsplit(":", 2)[0])
    self.interact(source_id=event, stop_phase=stop_phase)


def _background(self, stable):
    self._require_event(stable)
    self.travel(stable.rsplit(":", 2)[0])
    event = next((item for item in self.model().events["background_events"] if item["id"] == stable), None)
    if event is None:
        raise ProtocolError("source background interaction missing: " + stable)
    approaches = self.model().approaches((event["x"], event["y"]))
    self.navigate(set(approaches))
    self.face(approaches[self.position()])
    self.send("press a", "wait 2")
    self.drain()


# Singles the route does not teach or evolve. Ice Beam and Dig are already known.
_EXPENDABLE = ("tm34", "tm11", "tm28", "tm24", "tm13", "tm21", "moonStone")
# Stored after the Hideout, once Silph Scope is in the bag. Medicines, Cut, and the Scope stay.
_STORABLE = ("pokeBall", "greatBall", "tm34", "tm11", "tm28", "tm24", "tm13", "tm21",
             "moonStone", "nugget", "ssTicket", "domeFossil", "liftKey")


def _ensure_bag_room(self, needed):
    """The bag holds 20. A new key item needs a free slot before the talk."""
    while 20 - len(self.inventory()["slots"]) < needed:
        item = next((key for key in _EXPENDABLE if self.quantity(key) == 1), None)
        if item is None:
            raise ProtocolError("no unused single can be tossed for a required item")
        self.toss_single(item)
        self.summary.setdefault("tossed", []).append(item)


def _store_unused(self):
    """Deposit unused stacks at the Center PC. The Scope stays in the bag."""
    if len(self.inventory()["slots"]) <= 12:
        return
    self._source_waypoint(13, 4)
    self.face("up")
    self.send("wait 1", "press a", "wait 2")
    self.require(root="pc", **{"pc.phase": "top"})
    self.select("pc.menu.selected", 2)
    self.send("press a")
    self.require(root="itemPC", **{"item_pc.phase": "menu"})
    self.select("item_pc.menu.selected", 2)
    self.send("press a")
    self.require(**{"item_pc.phase": "list", "item_pc.operation": "deposit"})
    while len(self.inventory()["slots"]) > 12:
        before = self.inventory()
        item = next((key for key in _STORABLE if self.quantity(key) > 0), None)
        if item is None:
            break
        slots = before["slots"]
        index = next(i for i, slot in enumerate(slots, 1) if slot["id"] == item)
        quantity = slots[index - 1]["quantity"]
        stored = self.state["session"]["item_storage"]["slots"]
        totals = {slot["id"]: sum(row["quantity"] for row in stored if row["id"] == slot["id"]) for slot in stored}
        self.select("item_pc.selected", index)
        self.send("press a")
        if lookup(self.state, "item_pc.phase") == "quantity":
            for _ in range(quantity - 1):
                self.send("press up")
            self.send("press a")
        self.require(**{"item_pc.phase": "message", "item_pc.result.ok": True})
        after = self.inventory()
        actual = self.state["session"]["item_storage"]["slots"]
        actual_totals = {slot["id"]: sum(row["quantity"] for row in actual if row["id"] == slot["id"])
                         for slot in actual}
        totals[item] = totals.get(item, 0) + quantity
        if (after["slots"] != slots[:index - 1] + slots[index:]
                or after["money"] != before["money"] or actual_totals != totals):
            raise ProtocolError("item PC deposit did not conserve the exact earned stack")
        self.summary.setdefault("item_deposits", []).append({"item": item, "quantity": quantity})
        self.send("press a")
        self.require(**{"item_pc.phase": "list"})
    self.send("press b", "press b", "press b")
    self.require(root="overworld")


def _pickup(self, stable, item, flag=None):
    completed = flag or "PICKUP:" + stable
    if self.flag(completed):
        if flag and self.quantity(item) < 1:
            raise ProtocolError("completed earned reward is absent: " + item)
        return
    if self.quantity(item) < 1:
        self._ensure_bag_room(1)
    before = self.quantity(item)
    self._visit_event(stable)
    if self.quantity(item) != before + 1 or (flag and not self.flag(flag)):
        raise ProtocolError("actual item transaction unavailable/incomplete: " + stable)
    self.summary.setdefault("rewards", []).append({
        "id": stable, "item": item, "observed_quantity": self.quantity(item), "flag": flag,
    })


def _event_offer(self, stable, choice="YES"):
    self.event_choices = {stable: choice}
    try:
        self._visit_event(stable)
    finally:
        self.event_choices = {}


def _use_item(self, item):
    if self.quantity(item) < 1:
        raise ProtocolError("earned Bag item unavailable: " + item)
    self.send("press b")
    self.pause_option("ITEM")
    self.send("press a")
    self.require(root="bag", **{"bag.phase": "list"})
    slot = next(index for index, row in enumerate(self.inventory()["slots"], 1) if row["id"] == item)
    self.select("bag.selected", slot)
    self.send("press a", "press a")
    if item == "escapeRope":
        self.require(**{"bag.phase": "field-confirm"})
        self.select("bag.menu.selected", 2)
        self.send("press a")
    self.drain()
    if self.state.get("root") != "overworld":
        raise ProtocolError("actual field-item owner unavailable/incomplete: " + item)


def _teach_machine(self, item, move, species, replace_move):
    """Teach one HM by replacing a named move. The machine is not consumed."""
    index = next((slot for slot, mon in enumerate(self.party(), 1) if mon.get("species") == species), None)
    if index is None:
        raise ProtocolError("machine target is not in the party: " + species)
    mon = self.party()[index - 1]
    if move in (mon.get("moves") or []):
        return index
    if self.quantity(item) < 1:
        raise ProtocolError("earned machine missing: " + item)
    quantity = self.quantity(item)
    before = list(mon.get("moves") or [])
    replace = next((slot for slot, key in enumerate(before) if key == replace_move), None)
    if replace is None:
        raise ProtocolError("replace move is not known: " + replace_move)
    expected = list(before)
    expected[replace] = move
    self.send("press b")
    self.pause_option("ITEM")
    self.send("press a")
    self.require(root="bag", **{"bag.phase": "list"})
    selected = next((slot for slot, row in enumerate(self.inventory()["slots"], 1) if row["id"] == item), None)
    if selected is None:
        raise ProtocolError("earned machine missing from Bag: " + item)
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
            self.send("press a" if lookup(self.state, "learning.dialog_ready") else "wait 3")
        elif phase == "ask":
            self.select("learning.selected", 1)
            self.send("press a")
        elif phase == "replace":
            known = sequence(lookup(self.state, "learning.known_moves"), "known moves")
            slot = next((cursor for cursor, learned in enumerate(known, 1) if learned.get("key") == replace_move), None)
            if slot is None:
                raise ProtocolError("replace move is not known: " + replace_move)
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
    if list(after.get("moves") or []) != expected or self.quantity(item) != quantity:
        raise ProtocolError("actual reusable machine teaching did not complete: " + move)
    self.send("press b")
    self.require(root="overworld")
    self.summary.setdefault("equipment_preparation", []).append({
        "item": item, "move": move, "party_index": index, "species": species,
        "known_moves": expected, "replaced": replace_move, "quantity": quantity,
    })
    return index


def _move_index(self, species, move):
    for index, mon in enumerate(self.party(), 1):
        if mon.get("species") == species and move in (mon.get("moves") or []):
            return index
    raise ProtocolError("field move is not known: " + species + " " + move)


def _use_field(self, index, move):
    if move in {"surf", "strength"} and not self.observe("midgame-state").get("fieldRuntime", {}).get("installed"):
        raise ProtocolError("field travel controller is not integrated: " + move)
    self.send("press b")
    self.pause_option("POKEMON")
    self.send("press a")
    self.require(root="party")
    self.select("party_ui.selected", index)
    self.send("press a")
    options = sequence(lookup(self.state, "party_ui.menu.options"), "field options")
    if options.count(move.upper()) != 1:
        raise ProtocolError("unavailable actual party field action: " + move)
    self.select("party_ui.menu.selected", options.index(move.upper()) + 1)
    self.send("press a")
    self.require(root="fieldTravel")
    self.drain()
    result = self.observe("midgame-state").get("fieldRuntime", {}).get("last")
    if not isinstance(result, dict) or result.get("key") != move or result.get("kind") != "complete":
        raise ProtocolError("actual field travel did not complete: " + move)


def _push_boulder(self):
    candy = _sid("WARDENS_HOUSE", 2)
    if self.flag("PICKUP:" + candy):
        return
    house = self.zone("WardensHouse")
    self.travel(house)
    stone = _boulder(self)
    if stone is None or (stone.get("x"), stone.get("y")) != (10, 4):
        self._use_field(self._move_index("blastoise", "strength"), "strength")
        self._source_waypoint(7, 4)
        self.face("right")
        self.send("press right", "wait 10")
        self.drain()
        stone = _boulder(self)
        if stone is None or (stone.get("x"), stone.get("y")) != (10, 4):
            raise ProtocolError("actual Warden actor did not complete the source boulder push")
    if self.position() != (9, 4):
        self.send("press right", "wait 10")
        self.drain()
    self.require(**{"player.x": 9, "player.y": 4})
    self._pickup(candy, "rareCandy")


def _boulder(self):
    wanted = _sid("WARDENS_HOUSE", 3)
    return next((npc for npc in sequence(self.state.get("npcs", []), "npcs")
                 if npc.get("source_event_id") == wanted), None)


def _pond_surf(self):
    self.travel(self.zone("FuchsiaGoodRodHouse"))
    self._fixed_warp(1, (2, 1))
    self._source_waypoint(29, 22)
    self.face("up")
    self._use_field(self._move_index("blastoise", "surf"), "surf")
    if self.observe("midgame-state").get("fieldTravel", {}).get("mode") != "surfing":
        raise ProtocolError("actual Fuchsia pond Surf did not enter water")
    self.send("press down", "wait 10")
    self.drain()
    if self.observe("midgame-state").get("fieldTravel", {}).get("mode") != "walking":
        raise ProtocolError("actual Surf landing did not return to walking")


def _koga_goals(self):
    cerulean = _cj()
    model = self.models[self.zone("FuchsiaGym")]
    event = next(item for item in model.events["objects"] if item["id"] == cerulean.KOGA)
    return set(model.approaches((event["x"], event["y"])))


def _require_soul_badge(self):
    if (not self.flag("BADGE_SOUL") or not self.flag("EVENT_GOT_TM06") or self.quantity("tm06") < 1):
        raise ProtocolError("actual Koga win/badge/TM06 transaction missing")


def _note_safari_battle(self):
    baseline = getattr(self, "safari_battle_before", None)
    if baseline is None or self.state.get("root") == "safariBattle":
        return
    completed = self._safari_observation().get("lastBattle") or {}
    if (completed.get("encounter") != baseline["encounter"]
            or self.inventory() != baseline["inventory"]
            or [mon["xp"] for mon in self.party()][:len(baseline["xp"])] != baseline["xp"]):
        raise ProtocolError("Safari exit changed ordinary resources or lacks terminal encounter receipt")
    self.summary.setdefault("safari_battles", []).append(copy.deepcopy(completed))
    self.safari_battle_before = None


def _safari_observation(self):
    safari = self.observe("midgame-state").get("safari") or {}
    if not safari.get("sessionInstalled") or not safari.get("battleRegistered"):
        raise ProtocolError("Safari requires installed resource and battle owners")
    return safari


def _advance_safari_passage(self):
    if self.state.get("root") != "safariPassage":
        return True
    passage = self._safari_observation().get("passage") or {}
    if self.state.get("root") != "safariPassage":
        return True
    phase = passage.get("phase")
    if phase == "failed":
        raise ProtocolError("actual Safari passage failed: " + str(passage.get("lastFailure")))
    if phase == "announcement":
        self.send("press a")
    elif phase in {"before", "fade", "after"}:
        self.send("wait 3")
    else:
        raise ProtocolError("unexpected Safari passage phase: " + str(phase))
    return True


def _advance_safari_battle(self):
    if self.state.get("root") != "safariBattle":
        return True
    safari = self._safari_observation()
    battle = safari.get("battle") or {}
    if not battle.get("active") or battle.get("lastFailure"):
        raise ProtocolError("actual Safari battle unavailable/failed: " + str(battle))
    if getattr(self, "safari_battle_before", None) is None:
        self.safari_battle_before = {
            "encounter": battle.get("encounter"),
            "inventory": copy.deepcopy(self.inventory()),
            "xp": [mon["xp"] for mon in self.party()],
        }
    if battle.get("phase") == "message":
        self.send("press a")
    elif battle.get("phase") == "action":
        self.send("wait 3")
    elif battle.get("phase") == "command":
        menu = battle.get("menu") or {}
        if not menu.get("active") or menu.get("columns") != 2 or menu.get("options") != ["BALL", "BAIT", "ROCK", "RUN"]:
            raise ProtocolError("actual Safari command menu differs")
        target = 4
        selected = battle.get("selected")
        if type(selected) is not int:
            raise ProtocolError("actual Safari command menu differs")
        if (selected - 1) % 2 != (target - 1) % 2:
            self.send("press right" if target % 2 == 0 else "press left")
        elif (selected - 1) // 2 != (target - 1) // 2:
            self.send("press down" if target > 2 else "press up")
        else:
            inventory = copy.deepcopy(self.inventory())
            xp = [mon["xp"] for mon in self.party()]
            turns = battle.get("turns")
            self.send("press a")
            after = self._safari_observation().get("battle") or {}
            turn = after.get("lastTurn") or {}
            if after.get("turns") != turns + 1 or turn.get("command") != "run":
                raise ProtocolError("Safari command did not actually commit")
            if (self.inventory() != inventory or [mon["xp"] for mon in self.party()][:len(xp)] != xp
                    or (turn.get("before") or {}).get("steps") != (turn.get("after") or {}).get("steps")):
                raise ProtocolError("Safari turn changed ordinary bag, money, XP or steps")
            if (turn.get("before") or {}).get("balls") != (turn.get("after") or {}).get("balls"):
                raise ProtocolError("Safari RUN spent a ball")
            self.summary.setdefault("safari_turns", []).append(copy.deepcopy(turn))
    else:
        raise ProtocolError("unexpected Safari battle phase: " + str(battle.get("phase")))
    return True


def _advance_field_travel(self):
    if self.state.get("root") != "fieldTravel":
        return True
    observed = self.observe("midgame-state")
    if self.state.get("root") != "fieldTravel":
        return True
    runtime = observed.get("fieldRuntime") or {}
    if runtime.get("installed") is not True:
        raise ProtocolError("FieldTravel runtime observation unavailable")
    phase = runtime.get("phase")
    if phase == "destination":
        raise ProtocolError("field travel destination picking is not on this route")
    if phase == "confirm":
        menu = (observed.get("fieldUI") or {}).get("menu") or {}
        if menu.get("options") != ["NO", "YES"]:
            raise ProtocolError("actual field travel confirmation differs")
        if menu.get("selected") != 2:
            self.send("press down")
        self.send("press a")
    elif phase == "announce":
        self.send("press a")
    elif phase in {"moving", "push", "fade"}:
        self.send("wait 3")
    elif phase == "result":
        raise ProtocolError("actual field travel failed: " + str(runtime.get("last")))
    else:
        raise ProtocolError("unavailable field travel phase: " + str(phase))
    return True


def _project_hideout_lift(self, model, event):
    """Cabin landing for a hideout floor exit. Other maps, and tests without evidence, stay on the generic warp."""
    source = getattr(model, "source_data", None)
    if not isinstance(source, dict) or source.get("source_map_constant") not in HIDEOUT_FLOORS:
        return None
    evidence = getattr(self, "build_evidence", None)
    if evidence is None:
        return None
    try:
        scenes = _cj().StagedSource(evidence).read("data/rocketHideoutStory/scenes.json")["scenes"]
    except (ProtocolError, KeyError, TypeError, OSError):
        return None
    for floor in scenes.get("elevator") or ():
        if model.name != floor.get("map_id"):
            continue
        for index, exit in enumerate(floor.get("exits") or (), start=1):
            if event.get("source_index") != exit.get("warp"):
                continue
            cabin = self.models.get(self.zone("RocketHideoutElevator"))
            if cabin is None:
                raise ProtocolError("hideout elevator model is missing")
            return cabin.name, (index + 1 + cabin.padding, 1)
    return None


def _quest_set(self, name):
    try:
        return self.flag(name) is True
    except ProtocolError:
        return False


def _drop_departed_tiles(self):
    """Open tiles the source has already hidden. Standing trainers stay solid."""
    blocks = getattr(self, "_route_blocks", None)
    if not isinstance(blocks, dict):
        return
    models = getattr(self, "models", None) or {}
    for object_id, flag in DEPARTED_ACTORS:
        if not _quest_set(self, flag):
            continue
        zone = object_id.rsplit(":", 2)[0]
        tiles = blocks.get(zone)
        model = models.get(zone)
        if not tiles or model is None:
            continue
        event = next((item for item in model.events.get("objects", []) if item.get("id") == object_id), None)
        if event is not None:
            tiles.discard((event["x"], event["y"]))


def install(cls):
    names = (
        "_phase_game_corner", "_phase_hideout_key", "_phase_hideout_giovanni", "_phase_hideout_exit",
        "_phase_tower_rival", "_phase_tower_ghost", "_phase_tower_flute", "_phase_snorlax",
        "_phase_fuchsia_road", "_phase_safari", "_phase_strength", "_phase_koga_prep",
        "_seal_soul_badge", "_phase_koga", "_koga_stock", "_stock_koga", "_lead_full",
        "_enter_route15_east", "_buy_koga_item", "_buy_koga_reserved",
        "_ensure_fuchsia", "_set_leg", "_zone_in", "_yield_fight", "_fight_blocking", "_heal_if_hurt",
        "_stock_antidotes", "_stock_lavender", "_inject_mart", "_enter_hideout",
        "_reach_b4f_stairs", "_warp_cells", "_cells_reachable", "_b4f_reaches",
        "_reach_elevator", "_ride_hideout_floor", "_exit_hideout_lift",
        "_tower_floor", "_ensure_tower_floor", "_tower_scenes", "_bind_tower_rival",
        "_wake_route12", "_open_walk", "_enter_route14", "_finish_to_fuchsia",
        "_inside_safari", "_safari_admit", "_safari_rank", "_safari_leg_done", "_at_safari_start",
        "_safari_legs", "_remember_script", "_fixed_hideout", "_fixed_leg", "_fixed_warp", "_play_direction",
        "_source_waypoint", "_ensure_owner_map", "_owner_mapping", "_require_event",
        "_visit_event", "_background", "_ensure_bag_room", "_store_unused", "_pickup", "_event_offer", "_use_item",
        "_teach_machine", "_move_index", "_use_field", "_push_boulder", "_pond_surf",
        "_koga_goals", "_require_soul_badge", "_note_safari_battle", "_safari_observation",
        "_advance_safari_passage", "_advance_safari_battle", "_advance_field_travel",
        "_project_hideout_lift",
    )
    for name in names:
        setattr(cls, name, globals()[name])
    # Planning and the walk both rebuild route blocks. Drop hidden tiles after
    # each rebuild so a departed Rocket does not seal the cell he left.
    block = cls._block_trainers
    reach = cls._reach_cost

    def _block_trainers(self, spare=None):
        block(self, spare)
        _drop_departed_tiles(self)

    def _reach_cost(self, target_id, goal=None):
        _drop_departed_tiles(self)
        return reach(self, target_id, goal)

    # The fight plan builds its own blocks from floor objects. A departed
    # Snorlax is not a sight trainer, so the drop above never reaches that plan.
    hidden = cls._hidden_actors

    def _hidden_actors(self):
        gone = set(hidden(self))
        for object_id, flag in DEPARTED_ACTORS:
            if _quest_set(self, flag):
                gone.add(object_id)
        return gone

    cls._block_trainers = _block_trainers
    cls._reach_cost = _reach_cost
    cls._hidden_actors = _hidden_actors
    # A missing lane on the west road is the gatehouse, not a trainer fight.
    reach_grass = cls._reach_grass

    def _reach_grass(self, names=None):
        try:
            return reach_grass(self, names)
        except ProtocolError as error:
            if (names != ("Route15",)
                    or not str(error).startswith("no grass lane outside trainer sight on Route15")
                    or self.state.get("zone_id") != self.zone("Route15")
                    or self.position()[0] > 10):
                raise
            self._enter_route15_east()
            return reach_grass(self, names)

    cls._reach_grass = _reach_grass
