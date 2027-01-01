"""Surf from Fuchsia to Seafoam, then west through the cave to Cinnabar.

Blocks $18 and $19 seal Route 20's east sea from the west sea, in this Source
and in pokered. The crossing is the Seafoam cave. After the boulder puzzle,
the west 1F door opens onto the sea that sourceMaps.connection sends to
Cinnabar. Route 21 is the alternative when that cave was skipped or already
finished, not a replacement for a broken coast.
"""
from collections import deque

from tools.harness.late_sea import (
    COAST_LINE, CONNECTION_LINE, DIRS, ProtocolError, coast_tables, connection_target,
    land_surface, load_index, load_map, pair_blocked, phase_entry, phase_exit,
    project_connection, require_field_move, surf_surface, warp_arrival, water_rules, drive,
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


def select_cinnabar_phase(seafoam="crossing"):
    """Route 20 after the cave. Route 21 only when Seafoam was skipped or already done."""
    if seafoam == "crossing":
        return "route20-cinnabar"
    if seafoam in ("skipped", "done"):
        return "route21-cinnabar"
    raise ProtocolError(
        "Seafoam choice for the Cinnabar route is crossing, skipped, or done (" + str(seafoam) + ")"
    )


def selected_cinnabar_name():
    return select_cinnabar_phase("crossing")


def _surf_components(data, tilesets, occupied):
    cells = []
    for y in range(data.height):
        for x in range(data.width):
            if (x, y) in occupied:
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


def _land_pocket(data, seed):
    pocket = set()
    queue = [seed]
    while queue:
        cell = queue.pop()
        if cell in pocket:
            continue
        x, y = cell
        if not (0 <= x < data.width and 0 <= y < data.height):
            continue
        if not land_surface(data.terrain(x, y)):
            continue
        pocket.add(cell)
        for dx, dy in DIRS.values():
            queue.append((x + dx, y + dy))
    return pocket


def _west_sea(route, cin, tilesets, occupied):
    """The surf component that contains every legal x=0 step onto Cinnabar."""
    components = _surf_components(route, tilesets, occupied)
    west = None
    for y in range(route.height):
        if (0, y) in occupied or not surf_surface(route.terrain(0, y), route.tileset, tilesets):
            continue
        projected = project_connection(route, 0, y, "left", cin)
        if projected is None or not land_surface(cin.terrain(*projected)):
            continue
        if cin.collision[projected[1]][projected[0]] != 0:
            continue
        comp = next(item for item in components if (0, y) in item)
        if west is not None and west is not comp:
            raise ProtocolError(
                "Route 20's Cinnabar edge sits on more than one surf component ("
                + CONNECTION_LINE + ")"
            )
        west = comp
    if west is None:
        raise ProtocolError(
            "Route 20 has no surf cell on x=0 that sourceMaps.connection lands on Cinnabar ("
            + CONNECTION_LINE + ", Source/data/zCoast/Route20.json)"
        )
    return west


def _west_door(route, west):
    doors = []
    for index, warp in enumerate(route.warps, 1):
        dest = warp.get("destination") or {}
        if dest.get("map") != "SEAFOAM_ISLANDS_1F":
            continue
        pocket = _land_pocket(route, (warp["x"], warp["y"]))
        touches = False
        for x, y in pocket:
            for dx, dy in DIRS.values():
                if (x + dx, y + dy) in west:
                    touches = True
        if touches:
            doors.append((index, warp, pocket))
    if len(doors) != 1:
        raise ProtocolError(
            "Route 20 has " + str(len(doors)) + " Seafoam doors on the west sea ("
            + CONNECTION_LINE + ", Source/data/zCoast/Route20.json)"
        )
    return doors[0]


def _cave_presses(leg):
    commands = []
    for item in leg:
        if item["kind"] != "walk":
            continue
        for step in item["steps"]:
            commands.append("press " + step["direction"])
            commands.append("wait 4")
    return commands


_CINNABAR_PLAN = None


def _plan_cinnabar():
    """Leave the solved cave by the west door, then surf to Cinnabar land."""
    from tools.harness.seafoam_journey import FLOORS, _leg, plan_seafoam
    foam = plan_seafoam()
    last = foam["visits"][-1]
    origin = (last["map"], last["end"][0], last["end"][1])
    index = load_index()
    floors = {name: load_map(name, index) for name in FLOORS}
    names = ["Route20", "CinnabarIsland"]
    maps, tilesets, pairs, blocked = _load(names)
    route, cin = maps["Route20"], maps["CinnabarIsland"]
    west = _west_sea(route, cin, tilesets, blocked["Route20"])
    door_index, door, pocket = _west_door(route, west)
    exits = []
    for warp in floors["SeafoamIslands1F"].warps:
        dest = warp.get("destination") or {}
        if dest.get("kind") != "last_outdoor_map" or dest.get("warp_index") != door_index:
            continue
        goal = ("SeafoamIslands1F", warp["x"], warp["y"])
        leg = _leg(floors, coast_tables(), foam["flags"], {}, origin, goal)
        exits.append({
            "x": warp["x"], "y": warp["y"], "warp": warp["id"], "length": len(leg), "leg": leg,
        })
    if not exits:
        raise ProtocolError(
            "Seafoam 1F has no last_outdoor_map warp back to " + door["id"]
            + " (" + COAST_LINE + ")"
        )
    chosen = min(exits, key=lambda item: (item["length"], item["x"], item["y"]))
    for item in exits:
        item["chosen"] = item is chosen
    arrival = warp_arrival(route, door)
    if (arrival[0], arrival[1]) not in pocket:
        raise ProtocolError(
            "Route 20 west door arrival is off its land pocket (" + CONNECTION_LINE + ")"
        )
    goals = set()
    for y in range(cin.height):
        for x in range(cin.width):
            if (x, y) in blocked["CinnabarIsland"] or cin.collision[y][x] != 0:
                continue
            if land_surface(cin.terrain(x, y)):
                goals.add(("CinnabarIsland", x, y))
    start = ("Route20", arrival[0], arrival[1], "walking")
    found, prev = _shortest(maps, blocked, tilesets, pairs, [start], goals, set(names))
    if found is None:
        raise ProtocolError(
            "the Seafoam west door does not reach Cinnabar land on its surf component of "
            + str(len(west)) + " cells (" + door["id"] + ", " + CONNECTION_LINE + ")"
        )
    steps = _unwind(prev, found)
    for step in steps:
        if step["mode"] == "surfing" and (step["map"] != "Route20" or (step["x"], step["y"]) not in west):
            raise ProtocolError(
                "the west surf leaves the Seafoam door's component (" + CONNECTION_LINE + ")"
            )
    published = []
    for item in exits:
        published.append({
            "x": item["x"], "y": item["y"], "warp": item["warp"],
            "length": item["length"], "chosen": item["chosen"],
        })
    return {
        "phase": "route20-cinnabar",
        "seafoam_end": {"map": origin[0], "x": origin[1], "y": origin[2]},
        "west_door": {
            "id": door["id"],
            "index": door_index,
            "x": door["x"],
            "y": door["y"],
            "component_size": len(west),
        },
        "indoor_exit": {
            "map": "SeafoamIslands1F",
            "x": chosen["x"],
            "y": chosen["y"],
            "warp": chosen["warp"],
        },
        "exits": published,
        "cave": chosen["leg"],
        "cave_commands": _cave_presses(chosen["leg"]),
        "entry": {"map": "Route20", "x": arrival[0], "y": arrival[1], "mode": "walking"},
        "exit": {"map": found[0], "x": found[1], "y": found[2], "mode": found[3]},
        "steps": steps,
    }


def plan_cinnabar():
    global _CINNABAR_PLAN
    if _CINNABAR_PLAN is None:
        _CINNABAR_PLAN = _plan_cinnabar()
    return _CINNABAR_PLAN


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
        commands = list(plan["cave_commands"])
        commands.extend(_commands(plan, user))
        return {"plan": plan, "commands": commands, "user": user}

    def play(self, journey):
        journey.checkpoint(phase_entry(self.name))
        flags = {"BADGE_SOUL": journey.flag("BADGE_SOUL"), "BADGE_RAINBOW": journey.flag("BADGE_RAINBOW")}
        produced = self.script(journey.party(), flags)
        drive(journey, produced["commands"])
        journey.summary.setdefault("late_sea", []).append({
            "phase": self.name, "user": produced["user"], "exit": produced["plan"]["exit"],
        })
        journey.checkpoint(phase_exit(self.name))


SURF_PHASE = _SurfPhase()
CINNABAR_PHASE = _CinnabarPhase()
