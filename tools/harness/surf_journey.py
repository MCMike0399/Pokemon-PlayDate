"""Surf from Fuchsia to the Route 20 Seafoam door, and the missing Cinnabar link.

Coordinates come from the map JSON and sourceMaps.connection. A path onto
Cinnabar is not invented when the west sea does not touch the east sea.
While that search finds no path, the late route uses Route 21 instead.
"""
from collections import deque

from tools.harness.late_sea import (
    CONNECTION_LINE, DIRS, ProtocolError, connection_target, land_surface, load_index,
    load_map, pair_blocked, phase_entry, phase_exit, project_connection, require_field_move,
    surf_surface, water_rules, drive,
)


def _step_mode(mode, terrain, tileset, tilesets):
    land = land_surface(terrain)
    surf = surf_surface(terrain, tileset, tilesets)
    if mode == "walking":
        if land:
            return "walking"
        if surf:
            return "surfing"
    elif surf:
        return "surfing"
    elif land:
        return "walking"
    return None


def _load(names):
    index = load_index()
    maps = {name: load_map(name, index) for name in names}
    tilesets, pairs = water_rules()
    blocked = {
        name: {(obj["x"], obj["y"]) for obj in data.objects}
        for name, data in maps.items()
    }
    return maps, tilesets, pairs, blocked


def _neighbors(maps, blocked, tilesets, pairs, map_name, x, y, mode, allowed):
    data = maps[map_name]
    here = data.terrain(x, y)
    found = []
    for direction, (dx, dy) in DIRS.items():
        nx, ny = x + dx, y + dy
        if 0 <= nx < data.width and 0 <= ny < data.height:
            if (nx, ny) in blocked[map_name]:
                continue
            terrain = data.terrain(nx, ny)
            if pair_blocked(data.tileset, here, terrain, pairs):
                continue
            nxt = _step_mode(mode, terrain, data.tileset, tilesets)
            if nxt:
                found.append((map_name, nx, ny, nxt, direction))
            continue
        target_name = connection_target(data, direction, None)
        if target_name not in allowed or target_name not in maps:
            continue
        projected = project_connection(data, x, y, direction, maps[target_name])
        if projected is None or projected in blocked[target_name]:
            continue
        tx, ty = projected
        terrain = maps[target_name].terrain(tx, ty)
        nxt = _step_mode(mode, terrain, maps[target_name].tileset, tilesets)
        if nxt:
            found.append((target_name, tx, ty, nxt, direction))
    return found


def _shortest(maps, blocked, tilesets, pairs, starts, goals, allowed):
    queue = deque(starts)
    prev = {start: None for start in starts}
    while queue:
        state = queue.popleft()
        map_name, x, y, mode = state
        if state in goals or (map_name, x, y) in goals:
            return state, prev
        for nxt in _neighbors(maps, blocked, tilesets, pairs, map_name, x, y, mode, allowed):
            key = nxt[:4]
            if key in prev:
                continue
            prev[key] = (state, nxt[4])
            queue.append(key)
    return None, prev


def _unwind(prev, end):
    steps = []
    cursor = end
    while prev[cursor] is not None:
        parent, direction = prev[cursor]
        if parent[3] == "walking" and cursor[3] == "surfing":
            kind = "surf-start"
        elif parent[3] == "surfing" and cursor[3] == "walking":
            kind = "surf-stop"
        elif parent[0] != cursor[0]:
            kind = "cross"
        else:
            kind = "walk"
        steps.append({
            "kind": kind,
            "direction": direction,
            "map": cursor[0],
            "x": cursor[1],
            "y": cursor[2],
            "mode": cursor[3],
            "from_map": parent[0],
            "from": (parent[1], parent[2]),
        })
        cursor = parent
    steps.reverse()
    return steps


def _fuchsia_starts(maps, blocked):
    fuchsia = maps["FuchsiaCity"]
    route = maps["Route19"]
    starts = []
    for x in range(fuchsia.width):
        y = fuchsia.height - 1
        if (x, y) in blocked["FuchsiaCity"] or not land_surface(fuchsia.terrain(x, y)):
            continue
        projected = project_connection(fuchsia, x, y, "down", route)
        if projected and land_surface(route.terrain(*projected)):
            starts.append(("FuchsiaCity", x, y, "walking"))
    return starts


def plan_surf():
    names = ["FuchsiaCity", "Route19", "Route20"]
    maps, tilesets, pairs, blocked = _load(names)
    starts = _fuchsia_starts(maps, blocked)
    if not starts:
        raise ProtocolError(
            "FuchsiaCity has no south land step onto Route 19 (" + CONNECTION_LINE + ")"
        )
    goals = set()
    chosen = {}
    for warp in maps["Route20"].warps:
        destination = warp.get("destination") or {}
        if destination.get("map") != "SEAFOAM_ISLANDS_1F":
            continue
        cell = (warp["x"], warp["y"])
        if not land_surface(maps["Route20"].terrain(*cell)):
            raise ProtocolError(
                "Route 20 Seafoam warp is not land: " + warp["id"] + " (Source/data/zCoast/Route20.json)"
            )
        goals.add(("Route20", warp["x"], warp["y"], "walking"))
        chosen[cell] = warp
    if not goals:
        raise ProtocolError("Route 20 has no warp to SEAFOAM_ISLANDS_1F (Source/data/zCoast/Route20.json)")
    found, prev = _shortest(maps, blocked, tilesets, pairs, starts, goals, set(names))
    if found is None:
        raise ProtocolError(
            "no walk or surf path from Fuchsia to a Route 20 Seafoam door ("
            + "Source/domain/fieldTravel.lua:123, " + CONNECTION_LINE + ")"
        )
    warp = chosen[(found[1], found[2])]
    steps = _unwind(prev, found)
    return {
        "phase": "surf-route19",
        "entry": {
            "map": steps[0]["from_map"],
            "x": steps[0]["from"][0],
            "y": steps[0]["from"][1],
            "mode": "walking",
        },
        "exit": {"map": "Route20", "x": found[1], "y": found[2], "mode": "walking", "warp": warp["id"]},
        "warp": {"id": warp["id"], "x": warp["x"], "y": warp["y"], "destination": warp["destination"]},
        "steps": steps,
    }


_ROUTE20_REPORT = None


def route20_split_report():
    """Cached search. Split means no walk or surf reaches Cinnabar land."""
    global _ROUTE20_REPORT
    if _ROUTE20_REPORT is not None:
        return _ROUTE20_REPORT
    names = ["FuchsiaCity", "Route19", "Route20", "CinnabarIsland"]
    maps, tilesets, pairs, blocked = _load(names)
    starts = _fuchsia_starts(maps, blocked)
    cin = maps["CinnabarIsland"]
    goals = set()
    for x in range(cin.width):
        for y in range(cin.height):
            if land_surface(cin.terrain(x, y)):
                goals.add(("CinnabarIsland", x, y))
    found, prev = _shortest(maps, blocked, tilesets, pairs, starts, goals, set(names))
    if found is not None:
        _ROUTE20_REPORT = {
            "split": False,
            "plan": {"phase": "route20-cinnabar", "steps": _unwind(prev, found), "exit": found},
            "message": None,
        }
        return _ROUTE20_REPORT
    route = maps["Route20"]
    surf_cells = []
    for y in range(route.height):
        for x in range(route.width):
            if (x, y) in blocked["Route20"]:
                continue
            if surf_surface(route.terrain(x, y), route.tileset, tilesets):
                surf_cells.append((x, y))
    components = []
    remaining = set(surf_cells)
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
        components.append(comp)

    def component_of(cell):
        for comp in components:
            if cell in comp:
                return comp
        return set()

    island = {
        (warp["x"], warp["y"])
        for warp in route.warps
        if (warp.get("destination") or {}).get("map") == "SEAFOAM_ISLANDS_1F"
    }
    land = set()
    queue = list(island)
    while queue:
        cell = queue.pop()
        if cell in land:
            continue
        x, y = cell
        if not (0 <= x < route.width and 0 <= y < route.height) or not land_surface(route.terrain(x, y)):
            continue
        land.add(cell)
        for dx, dy in DIRS.values():
            queue.append((x + dx, y + dy))
    legal = []
    for y in range(route.height):
        if not surf_surface(route.terrain(0, y), route.tileset, tilesets):
            continue
        projected = project_connection(route, 0, y, "left", cin)
        if projected is None or not land_surface(cin.terrain(*projected)):
            continue
        legal.append((y, projected, len(component_of((0, y)))))
    touching = set()
    for x, y in land:
        for dx, dy in DIRS.values():
            nxt = (x + dx, y + dy)
            if any(nxt in comp for comp in components):
                touching.add(nxt)
    east_size = len(component_of(next(iter(touching)))) if touching else 0
    west_sizes = sorted({size for _y, _cell, size in legal})
    route19_edge = set()
    for y in range(route.height):
        x = route.width - 1
        if not surf_surface(route.terrain(x, y), route.tileset, tilesets):
            continue
        if project_connection(route, x, y, "right", maps["Route19"]) is None:
            continue
        route19_edge.add(len(component_of((x, y))))
    message = (
        "Route 20 has no walk or surf path onto Cinnabar Island. "
        "Source/data/zCoast/Route20.json west connection is implemented by "
        + CONNECTION_LINE + " (target CINNABAR_ISLAND, adjustment 0). "
        "Surf components: " + str(sorted(len(comp) for comp in components)) + ". "
        "The Seafoam island land has " + str(len(land)) + " cells including doors "
        + str(sorted(island & land)) + " and touches a surf component of " + str(east_size)
        + " cells. Route 19 enters surf components of size " + str(sorted(route19_edge))
        + ". Legal Cinnabar land arrivals sit on a west-edge component of size "
        + str(west_sizes) + ". Pokered map maps/Route20.blk is the coast this phase will not invent."
    )
    _ROUTE20_REPORT = {"split": True, "plan": None, "message": message}
    return _ROUTE20_REPORT


def route20_west_is_split():
    return bool(route20_split_report()["split"])


def select_cinnabar_phase(split):
    if split:
        return "route21-cinnabar"
    return "route20-cinnabar"


def selected_cinnabar_name():
    return select_cinnabar_phase(route20_west_is_split())


def plan_cinnabar():
    report = route20_split_report()
    if report["split"]:
        raise ProtocolError(report["message"])
    return report["plan"]


def _commands(plan, user):
    commands = []
    for step in plan["steps"]:
        if step["kind"] == "surf-start":
            commands.append({
                "op": "field",
                "move": "surf",
                "party_index": user["party_index"],
                "species": user["species"],
                "direction": step["direction"],
            })
            continue
        commands.append("press " + step["direction"])
        commands.append("wait 4")
    return commands


class _SurfPhase:
    name = "surf-route19"

    def plan(self):
        return plan_surf()

    def script(self, party, flags):
        user = require_field_move(party, flags, "surf")
        plan = self.plan()
        return {"plan": plan, "commands": _commands(plan, user), "user": user}

    def play(self, journey):
        journey.checkpoint(phase_entry(self.name))
        flags = {"BADGE_SOUL": journey.flag("BADGE_SOUL"), "BADGE_RAINBOW": journey.flag("BADGE_RAINBOW")}
        produced = self.script(journey.party(), flags)
        drive(journey, produced["commands"])
        journey.summary.setdefault("late_sea", []).append({
            "phase": self.name, "user": produced["user"], "exit": produced["plan"]["exit"],
        })
        journey.checkpoint(phase_exit(self.name))


class _CinnabarPhase:
    name = "route20-cinnabar"

    def plan(self):
        return plan_cinnabar()

    def script(self, party, flags):
        user = require_field_move(party, flags, "surf")
        plan = self.plan()
        return {"plan": plan, "commands": _commands(plan, user), "user": user}

    def play(self, journey):
        journey.checkpoint(phase_entry(self.name))
        flags = {"BADGE_SOUL": journey.flag("BADGE_SOUL"), "BADGE_RAINBOW": journey.flag("BADGE_RAINBOW")}
        produced = self.script(journey.party(), flags)
        drive(journey, produced["commands"])
        journey.checkpoint(phase_exit(self.name))


SURF_PHASE = _SurfPhase()
CINNABAR_PHASE = _CinnabarPhase()
