"""Seafoam boulder holes. B4F is the bridge between the two B3F shores.

Strength clears on every map entry (fieldTravel.lua enter). Each floor asks for
it again. Filled holes stay blocked, and a current cell stays blocked until
both boulder flags for that current are set.
"""
from collections import deque

from tools.harness.late_sea import (
    COAST_LINE,
    DIRS,
    ProtocolError,
    PUSH_LINE,
    STRENGTH_CLEAR_LINE,
    coast_tables,
    drive,
    is_pushable,
    load_index,
    load_map,
    phase_entry,
    phase_exit,
    require_field_move,
    solve_holes,
    walk_cells,
    warp_arrival,
    warp_by_index,
    _holes_for,
    _visible,
    _walk_region,
)

FLOORS = (
    "SeafoamIslands1F",
    "SeafoamIslandsB1F",
    "SeafoamIslandsB2F",
    "SeafoamIslandsB3F",
    "SeafoamIslandsB4F",
)
SEAFOAM3 = ("EVENT_SEAFOAM3_BOULDER1_DOWN_HOLE", "EVENT_SEAFOAM3_BOULDER2_DOWN_HOLE")
SEAFOAM4 = ("EVENT_SEAFOAM4_BOULDER1_DOWN_HOLE", "EVENT_SEAFOAM4_BOULDER2_DOWN_HOLE")


def currents_clear(flags):
    return all(flags.get(flag) is True for flag in SEAFOAM3 + SEAFOAM4)


def active_currents(data, flags, tables):
    """Cells CoastStory.current still forces, plus the B4F tile that refuses Surf."""
    ident = data.index["id"]
    cells = set()
    if ident.endswith("SEAFOAM_ISLANDS_B3F") and not all(flags.get(flag) for flag in SEAFOAM3):
        cells.add((15, 8))
    if ident.endswith("SEAFOAM_ISLANDS_B4F") and not all(flags.get(flag) for flag in SEAFOAM3):
        cells.update(tables["b4_exit"])
    if ident.endswith("SEAFOAM_ISLANDS_B4F") and not all(flags.get(flag) for flag in SEAFOAM4):
        cells.add((7, 11))
    return cells


def _room(data, start, actors, holes, static):
    actor_at = {(actor["x"], actor["y"]): actor for actor in actors}
    hole_at = {(hole["x"], hole["y"]) for hole in holes}
    blocked = set(static)
    if start in blocked or start in hole_at or data.blocked_cell(*start):
        return [], []
    seen = {start}
    queue = [start]
    while queue:
        x, y = queue.pop()
        for dx, dy in DIRS.values():
            nxt = (x + dx, y + dy)
            if nxt in seen or nxt in blocked or nxt in hole_at:
                continue
            nx, ny = nxt
            if not (0 <= nx < data.width and 0 <= ny < data.height):
                continue
            if data.blocked_cell(nx, ny) and nxt not in actor_at:
                continue
            seen.add(nxt)
            queue.append(nxt)
    room_actors = [actor for actor in actors if (actor["x"], actor["y"]) in seen]
    room_holes = []
    for hole in holes:
        neighbors = ((hole["x"] + dx, hole["y"] + dy) for dx, dy in DIRS.values())
        if any(cell in seen for cell in neighbors):
            room_holes.append(hole)
    return room_actors, room_holes


def _components(data, actors, holes):
    static = {(obj["x"], obj["y"]) for obj in data.objects if not is_pushable(obj)}
    actor_cells = {(actor["x"], actor["y"]) for actor in actors}
    hole_cells = {(hole["x"], hole["y"]) for hole in holes}
    blocked = static | actor_cells
    seen = set()
    found = []
    for y in range(data.height):
        for x in range(data.width):
            start = (x, y)
            if start in seen or start in blocked or start in hole_cells or data.blocked_cell(x, y):
                continue
            region = _walk_region(data, start, blocked, hole_cells)
            seen |= region
            room_actors, room_holes = _room(data, start, actors, holes, static)
            warps = []
            arrivals = []
            for warp in data.warps:
                arrival = warp_arrival(data, warp)
                if arrival in region or (warp["x"], warp["y"]) in region:
                    warps.append(warp)
                    if arrival in region:
                        arrivals.append(arrival)
            found.append({
                "map": data.name,
                "start": arrivals[0] if arrivals else start,
                "region": region,
                "actors": room_actors,
                "holes": room_holes,
                "warps": warps,
                "static": static,
            })
    return found


def _visible_pushable(data, tables, flags):
    actors = []
    for obj in data.objects:
        if not is_pushable(obj):
            continue
        if not _visible(tables["visibility"].get(obj["id"]), flags):
            continue
        actors.append({"id": obj["id"], "x": obj["x"], "y": obj["y"]})
    return actors


def _linked(left, right, maps):
    right_constant = maps[right["map"]].index["id"].split(":", 1)[1]
    for warp in left["warps"]:
        dest = warp.get("destination") or {}
        if dest.get("map") != right_constant:
            continue
        arrived = warp_by_index(maps[right["map"]], dest["warp_index"])
        if warp_arrival(maps[right["map"]], arrived) in right["region"]:
            return True
    return False


def _b4_bridge(left, right, maps):
    if left["map"] != "SeafoamIslandsB3F" or right["map"] != "SeafoamIslandsB3F" or left is right:
        return False
    b4 = maps["SeafoamIslandsB4F"]
    objects = {(obj["x"], obj["y"]) for obj in b4.objects}

    def arrival(comp):
        cells = []
        for warp in comp["warps"]:
            dest = warp.get("destination") or {}
            if dest.get("map") != "SEAFOAM_ISLANDS_B4F":
                continue
            arrived = warp_by_index(b4, dest["warp_index"])
            cells.append(warp_arrival(b4, arrived))
        return cells

    goals = set(arrival(right))
    for start in arrival(left):
        for goal in goals:
            if walk_cells(b4, start, goal, objects) is not None:
                return True
    return False


def _reachable(comps, maps, entrance):
    seed = next((comp for comp in comps if comp["map"] == "SeafoamIslands1F" and entrance in comp["region"]), None)
    if seed is None:
        raise ProtocolError("Seafoam 1F entrance is not on open ground (Source/data/zCoast/SeafoamIslands1F.json)")
    seen = {id(seed)}
    queue = deque([seed])
    while queue:
        comp = queue.popleft()
        for other in comps:
            if id(other) in seen:
                continue
            if _linked(comp, other, maps) or _linked(other, comp, maps) or _b4_bridge(comp, other, maps):
                seen.add(id(other))
                queue.append(other)
    return [comp for comp in comps if id(comp) in seen]


def _world(flags, tables, maps, entrance):
    flag_map = {flag: True for flag in flags}
    comps = []
    for name in FLOORS:
        if name == "SeafoamIslandsB4F":
            continue
        data = maps[name]
        holes = [hole for hole in _holes_for(tables, data.index["id"]) if hole["flag"] not in flags]
        actors = []
        for actor in _visible_pushable(data, tables, flag_map):
            rules = tables["visibility"].get(actor["id"]) or []
            fallen = any(rule["id"] in flags and rule["equals"] is False for rule in rules)
            if not fallen:
                actors.append(actor)
        for comp in _components(data, actors, holes):
            if comp["map"] == "SeafoamIslands1F" and entrance in comp["region"]:
                comp["start"] = entrance
            comps.append(comp)
    return comps


def _search(entrance, maps, tables):
    queue = deque([frozenset()])
    previous = {frozenset(): None}
    while queue:
        flags = queue.popleft()
        if currents_clear({flag: True for flag in flags}):
            return _rebuild(flags, previous)
        for comp in _reachable(_world(flags, tables, maps, entrance), maps, entrance):
            if not comp["holes"] or not comp["actors"]:
                continue
            try:
                pushes, end, states = solve_holes(
                    maps[comp["map"]], comp["start"], comp["actors"], comp["holes"], comp["static"],
                )
            except ProtocolError:
                continue
            filled = frozenset(push["hole_flag"] for push in pushes if push["hole_flag"])
            nxt = flags | filled
            if nxt not in previous and filled:
                previous[nxt] = {
                    "before": flags,
                    "map": comp["map"],
                    "start": list(comp["start"]),
                    "pushes": pushes,
                    "end": list(end),
                    "states": states,
                    "flags": sorted(filled),
                }
                queue.append(nxt)
    raise ProtocolError(
        "Seafoam rooms never put both boulder pairs down the holes (" + COAST_LINE + ", " + PUSH_LINE + ")"
    )


def _rebuild(flags, previous):
    steps = []
    cursor = flags
    while previous[cursor] is not None:
        steps.append(previous[cursor])
        cursor = steps[-1]["before"]
    steps.reverse()
    return steps


def _boulder_cells(data, tables, flags, moved):
    cells = set()
    for obj in data.objects:
        if obj.get("sprite") != "SPRITE_BOULDER":
            cells.add((obj["x"], obj["y"]))
            continue
        rules = tables["visibility"].get(obj["id"]) or []
        if any(rule["id"] in flags and rule["equals"] is False for rule in rules):
            continue
        cells.add(moved.get(obj["id"], (obj["x"], obj["y"])))
    return cells


def _blocked(data, tables, flags, moved):
    holes = {(hole["x"], hole["y"]) for hole in _holes_for(tables, data.index["id"])}
    return _boulder_cells(data, tables, flags, moved) | holes | active_currents(data, flags, tables)


def _leg(maps, tables, flags, moved, origin, goal):
    nodes = {origin, goal}
    for name, data in maps.items():
        for warp in data.warps:
            if data.collision[warp["y"]][warp["x"]] == 0:
                nodes.add((name, warp["x"], warp["y"]))
    by_map = {}
    for name, x, y in nodes:
        by_map.setdefault(name, []).append((x, y))
    parents = {origin: None}
    queue = deque([origin])
    while queue:
        here = queue.popleft()
        if here == goal:
            path = []
            cursor = here
            while parents[cursor] is not None:
                path.append(parents[cursor][1])
                cursor = parents[cursor][0]
            path.reverse()
            return path
        map_name, x, y = here
        data = maps[map_name]
        blocked = _blocked(data, tables, flags, moved)
        for ox, oy in by_map[map_name]:
            nxt = (map_name, ox, oy)
            if nxt in parents:
                continue
            walk = walk_cells(data, (x, y), (ox, oy), blocked)
            if walk is None:
                continue
            parents[nxt] = (here, {"kind": "walk", "map": map_name, "steps": walk, "to": [ox, oy]})
            queue.append(nxt)
        for warp in data.warps:
            if (warp["x"], warp["y"]) != (x, y):
                continue
            dest = warp.get("destination") or {}
            target = dest.get("map")
            target_name = next((name for name in maps if maps[name].index["id"].endswith(":" + target)), None) if target else None
            if target_name is None:
                continue
            arrived = warp_by_index(maps[target_name], dest["warp_index"])
            cell = warp_arrival(maps[target_name], arrived)
            if maps[target_name].collision[cell[1]][cell[0]] != 0:
                continue
            nxt = (target_name, cell[0], cell[1])
            if nxt in parents:
                continue
            parents[nxt] = (here, {
                "kind": "warp", "from": map_name, "to_map": target_name,
                "warp": warp["id"], "arrival": list(cell),
            })
            queue.append(nxt)
    raise ProtocolError(
        "no walk from " + str(origin) + " to " + str(goal) + " (" + COAST_LINE + ", " + PUSH_LINE + ")"
    )


def _presses(steps):
    commands = []
    for step in steps:
        commands.append("press " + step["direction"])
        commands.append("wait 4")
    return commands


def _apply_push(flags, moved, push):
    if push["hole_flag"]:
        flags[push["hole_flag"]] = True
        moved.pop(push["boulder"], None)
    else:
        moved[push["boulder"]] = tuple(push["to"])


def plan_seafoam():
    from tools.harness.surf_journey import plan_surf
    surf = plan_surf()
    index = load_index()
    maps = {name: load_map(name, index) for name in FLOORS}
    tables = coast_tables()
    first = maps["SeafoamIslands1F"]
    door = surf["warp"]
    arrived = warp_by_index(first, door["destination"]["warp_index"])
    entrance = warp_arrival(first, arrived)
    visits = _search(entrance, maps, tables)
    flags = {}
    moved = {}
    player = ("SeafoamIslands1F", entrance[0], entrance[1])
    commands = []
    routed = []
    for visit in visits:
        goal = (visit["map"], visit["start"][0], visit["start"][1])
        leg = _leg(maps, tables, flags, moved, player, goal)
        visit_commands = []
        for item in leg:
            if item["kind"] == "walk":
                visit_commands.extend(_presses(item["steps"]))
        # FieldTravel.enter clears Strength. Ask again after the floor warp, before the pushes.
        visit_commands.append({"op": "field", "move": "strength"})
        data = maps[visit["map"]]
        cursor = (visit["start"][0], visit["start"][1])
        for push in visit["pushes"]:
            behind = tuple(push["player"])
            if cursor != behind:
                path = walk_cells(data, cursor, behind, _blocked(data, tables, flags, moved))
                if path is None:
                    raise ProtocolError(
                        visit["map"] + " cannot walk to the next boulder (" + PUSH_LINE + ", " + STRENGTH_CLEAR_LINE + ")"
                    )
                visit_commands.extend(_presses(path))
            visit_commands.append({
                "op": "push", "direction": push["direction"], "boulder": push["boulder"],
            })
            _apply_push(flags, moved, push)
            cursor = tuple(push["from"])
        if not any(push["hole_flag"] for push in visit["pushes"]):
            raise ProtocolError(visit["map"] + " visit set no hole flag (" + COAST_LINE + ")")
        commands.extend(visit_commands)
        routed.append({
            "map": visit["map"],
            "start": visit["start"],
            "end": visit["end"],
            "flags": visit["flags"],
            "pushes": visit["pushes"],
            "states": visit["states"],
            "leg": leg,
        })
        player = (visit["map"], visit["end"][0], visit["end"][1])
    if not currents_clear(flags):
        raise ProtocolError("Seafoam currents are still running (" + COAST_LINE + ")")
    return {
        "phase": "seafoam-strength",
        "entrance": {"map": "SeafoamIslands1F", "x": entrance[0], "y": entrance[1], "warp": arrived["id"]},
        "door": door,
        "visits": routed,
        "commands": commands,
        "flags": dict(flags),
        "currents_clear": True,
        "b4_exit": tables["b4_exit"],
        "strength_clears_on_entry": STRENGTH_CLEAR_LINE,
    }


class _SeafoamPhase:
    name = "seafoam-strength"

    def plan(self):
        return plan_seafoam()

    def script(self, party, flags):
        user = require_field_move(party, flags, "strength")
        plan = self.plan()
        commands = []
        for command in plan["commands"]:
            if isinstance(command, dict) and command.get("op") == "field":
                commands.append(dict(command, party_index=user["party_index"], species=user["species"]))
            else:
                commands.append(command)
        return {"plan": plan, "commands": commands, "user": user}

    def play(self, journey):
        journey.checkpoint(phase_entry(self.name))
        flags = {"BADGE_SOUL": journey.flag("BADGE_SOUL"), "BADGE_RAINBOW": journey.flag("BADGE_RAINBOW")}
        produced = self.script(journey.party(), flags)
        drive(journey, produced["commands"])
        journey.summary.setdefault("late_sea", []).append({
            "phase": self.name, "user": produced["user"], "flags": sorted(produced["plan"]["flags"]),
        })
        journey.checkpoint(phase_exit(self.name))


SEAFOAM_PHASE = _SeafoamPhase()
