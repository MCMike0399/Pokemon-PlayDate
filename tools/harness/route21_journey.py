"""Surf from Pallet Town down Route 21 onto Cinnabar.

This is the alternative when Seafoam was skipped or already finished. The
default after the boulder puzzle is the Route 20 west door. Fly to the authored
Pallet arrival when the party has Fly and the Thunder Badge. Otherwise the walk
starts on Route 1's south edge, the outdoor connection into Pallet.
"""
from tools.harness.late_sea import (
    CONNECTION_LINE, DIRS, ProtocolError, land_surface, load_json, phase_entry, phase_exit,
    project_connection, require_field_move, surf_surface, drive,
)
from tools.harness.surf_journey import _commands, _load, _shortest, _unwind

FLY_LINE = "Source/data/fieldTravel.json"
DESTINATION_LINE = "Source/domain/fieldTravel.lua:95"


def _pallet_fly():
    entries = load_json(FLY_LINE).get("fly") or []
    found = [entry for entry in entries if entry.get("name") == "PalletTown"]
    if len(found) != 1:
        raise ProtocolError("Pallet Town is not one Fly destination (" + FLY_LINE + ")")
    entry = found[0]
    if entry.get("id") != "pokered:PALLET_TOWN":
        raise ProtocolError("Pallet Fly id differs from pokered:PALLET_TOWN (" + FLY_LINE + ")")
    return {"map": "PalletTown", "x": entry["x"], "y": entry["y"], "id": entry["id"]}


def _components(data, tilesets, blocked):
    cells = []
    for y in range(data.height):
        for x in range(data.width):
            if (x, y) in blocked:
                continue
            if surf_surface(data.terrain(x, y), data.tileset, tilesets):
                cells.append((x, y))
    remaining = set(cells)
    comps = []
    while remaining:
        start = min(remaining)
        queue = [start]
        remaining.remove(start)
        comp = {start}
        while queue:
            x, y = queue.pop()
            for dx, dy in DIRS.values():
                nxt = (x + dx, y + dy)
                if nxt in remaining:
                    remaining.remove(nxt)
                    comp.add(nxt)
                    queue.append(nxt)
        comps.append(comp)
    return comps


def _component_of(comps, cell):
    for comp in comps:
        if cell in comp:
            return comp
    return None


def route21_sea():
    """Component sizes for Pallet water, Route 21, and the Cinnabar landing edge."""
    maps, tilesets, _pairs, _blocked = _load(["PalletTown", "Route21", "CinnabarIsland"])
    pallet, route, cin = maps["PalletTown"], maps["Route21"], maps["CinnabarIsland"]
    # Count every surf tile. A swimmer stands on the sea; the walk still goes around them.
    comps = {name: _components(maps[name], tilesets, set()) for name in maps}
    entered = []
    for x in range(pallet.width):
        y = pallet.height - 1
        if not surf_surface(pallet.terrain(x, y), pallet.tileset, tilesets):
            continue
        projected = project_connection(pallet, x, y, "down", route)
        if projected is None or not surf_surface(route.terrain(*projected), route.tileset, tilesets):
            continue
        comp = _component_of(comps["Route21"], projected)
        entered.append((x, projected, comp))
    landings = []
    for x in range(route.width):
        y = route.height - 1
        if not surf_surface(route.terrain(x, y), route.tileset, tilesets):
            continue
        projected = project_connection(route, x, y, "down", cin)
        if projected is None or not land_surface(cin.terrain(*projected)):
            continue
        comp = _component_of(comps["Route21"], (x, y))
        landings.append((x, projected, comp))
    entered_comps = {id(item[2]) for item in entered if item[2] is not None}
    landing_comps = {id(item[2]) for item in landings if item[2] is not None}
    return {
        "pallet_surf_sizes": sorted(len(comp) for comp in comps["PalletTown"]),
        "route21_surf_sizes": sorted(len(comp) for comp in comps["Route21"]),
        "cinnabar_surf_sizes": sorted(len(comp) for comp in comps["CinnabarIsland"]),
        "entered_sizes": sorted({len(item[2]) for item in entered if item[2] is not None}),
        "landing_sizes": sorted({len(item[2]) for item in landings if item[2] is not None}),
        "shared": bool(entered_comps & landing_comps),
        "landings": [(x, list(cell)) for x, cell, _comp in landings],
    }


def _cinnabar_goals(cin):
    goals = set()
    for y in range(cin.height):
        for x in range(cin.width):
            if land_surface(cin.terrain(x, y)):
                goals.add(("CinnabarIsland", x, y))
    if not goals:
        raise ProtocolError("Cinnabar Island has no land (" + "Source/data/zCoast/CinnabarIsland.json)")
    return goals


def _route1_starts(maps, blocked):
    route, pallet = maps["Route1"], maps["PalletTown"]
    starts = []
    for x in range(route.width):
        y = route.height - 1
        if (x, y) in blocked["Route1"] or not land_surface(route.terrain(x, y)):
            continue
        projected = project_connection(route, x, y, "down", pallet)
        if projected and land_surface(pallet.terrain(*projected)) and projected not in blocked["PalletTown"]:
            starts.append(("Route1", x, y, "walking"))
    if not starts:
        raise ProtocolError(
            "Route 1 has no south land step onto Pallet Town (" + CONNECTION_LINE + ")"
        )
    return starts


def _one_path(maps, blocked, tilesets, pairs, starts, goals, allowed, label):
    found, prev = _shortest(maps, blocked, tilesets, pairs, starts, goals, allowed)
    if found is None:
        raise ProtocolError("no walk or surf path " + label + " (" + CONNECTION_LINE + ")")
    steps = _unwind(prev, found)
    if not steps:
        raise ProtocolError("empty path " + label)
    return {
        "entry": {
            "map": steps[0]["from_map"],
            "x": steps[0]["from"][0],
            "y": steps[0]["from"][1],
            "mode": "walking",
        },
        "exit": {"map": found[0], "x": found[1], "y": found[2], "mode": found[3]},
        "steps": steps,
    }


def optional_fly(party, flags):
    """Fly user when the move and Thunder Badge are both present. Absence is the walk."""
    try:
        return require_field_move(party, flags, "fly")
    except ProtocolError as error:
        text = str(error)
        if "requires the" in text or "is not known" in text:
            return None
        raise


def plan_route21():
    names = ["PalletTown", "Route21", "CinnabarIsland", "Route1"]
    maps, tilesets, pairs, blocked = _load(names)
    sea = route21_sea()
    if not sea["shared"]:
        raise ProtocolError(
            "Route 21 water does not join Pallet to a Cinnabar landing. "
            "Surf components " + str(sea["route21_surf_sizes"])
            + ". Pallet enters " + str(sea["entered_sizes"])
            + ". Landings sit on " + str(sea["landing_sizes"])
            + ". Pokered map maps/Route21.blk is the coast this phase will not invent. ("
            + CONNECTION_LINE + ")"
        )
    fly = _pallet_fly()
    cell = (fly["x"], fly["y"])
    pallet = maps["PalletTown"]
    if cell in blocked["PalletTown"] or not land_surface(pallet.terrain(*cell)):
        raise ProtocolError(
            "Pallet Fly arrival is not open land: " + str(cell) + " (" + FLY_LINE + ")"
        )
    goals = _cinnabar_goals(maps["CinnabarIsland"])
    allowed = set(names)
    from_fly = _one_path(
        maps, blocked, tilesets, pairs,
        [("PalletTown", fly["x"], fly["y"], "walking")],
        goals, allowed, "from the Pallet Fly arrival",
    )
    from_checkpoint = _one_path(
        maps, blocked, tilesets, pairs,
        _route1_starts(maps, blocked),
        goals, allowed, "from Route 1 onto Pallet",
    )
    return {
        "phase": "route21-cinnabar",
        "fly": fly,
        "from_fly": from_fly,
        "checkpoint": {
            "map": from_checkpoint["entry"]["map"],
            "x": from_checkpoint["entry"]["x"],
            "y": from_checkpoint["entry"]["y"],
            "reason": (
                "Route 1 south edge. It is the outdoor connection into Pallet when Fly "
                "or the Thunder Badge is missing (" + CONNECTION_LINE + ")."
            ),
        },
        "from_checkpoint": from_checkpoint,
        "sea": sea,
        "fly_line": FLY_LINE,
        "destination_line": DESTINATION_LINE,
    }


def _with_user(plan, user):
    return {"steps": plan["steps"], "user": user}


class _Route21Phase:
    name = "route21-cinnabar"

    def plan(self):
        return plan_route21()

    def script(self, party, flags):
        user = require_field_move(party, flags, "surf")
        flyer = optional_fly(party, flags)
        plan = self.plan()
        if flyer:
            chosen = plan["from_fly"]
            commands = [{
                "op": "field",
                "move": "fly",
                "party_index": flyer["party_index"],
                "species": flyer["species"],
                "destination": plan["fly"]["id"],
            }]
            commands.extend(_commands(_with_user(chosen, user), user))
            approach = "fly"
        else:
            chosen = plan["from_checkpoint"]
            commands = _commands(_with_user(chosen, user), user)
            approach = "route1"
        return {
            "plan": plan,
            "commands": commands,
            "user": user,
            "flyer": flyer,
            "approach": approach,
            "chosen": chosen,
        }

    def play(self, journey):
        journey.checkpoint(phase_entry(self.name))
        flags = {
            "BADGE_SOUL": journey.flag("BADGE_SOUL"),
            "BADGE_THUNDER": journey.flag("BADGE_THUNDER"),
        }
        produced = self.script(journey.party(), flags)
        drive(journey, produced["commands"])
        journey.summary.setdefault("late_sea", []).append({
            "phase": self.name,
            "approach": produced["approach"],
            "user": produced["user"],
            "exit": produced["chosen"]["exit"],
        })
        journey.checkpoint(phase_exit(self.name))


ROUTE21_PHASE = _Route21Phase()
