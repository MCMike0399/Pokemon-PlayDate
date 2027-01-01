"""Victory Road switches through the Indigo Plateau lobby.

The nearest 3F stair stays in the west cave. The exit uses the stair whose
return lands on the east 2F pocket, with the boulders back on their authored
cells. The 1F switch flag is cleared when 2F loads. Route 23 then clears the
2F and 3F switch flags, after the player has already left.
"""
from tools.harness.late_sea import (
    CONNECTION_LINE,
    PUSH_LINE,
    ROUTE23_RESET_LINE,
    STORY_LINE,
    SWITCH_CLEAR_LINE,
    ProtocolError,
    block_cells,
    drive,
    is_pushable,
    land_surface,
    load_index,
    load_map,
    phase_entry,
    phase_exit,
    project_connection,
    require_field_move,
    solve_switch,
    story_victory,
    walk_cells,
    warp_arrival,
    warp_by_index,
)


def _presses(steps):
    commands = []
    for step in steps:
        commands.append("press " + step["direction"])
        commands.append("wait 4")
    return commands


def _all_boulders(data):
    return {(obj["x"], obj["y"]) for obj in data.objects if obj.get("sprite") == "SPRITE_BOULDER"}


def _boulder_cells(data, placed):
    cells = _all_boulders(data)
    if placed.get("boulder") and placed.get("set"):
        cells.discard(tuple(placed["boulder"]))
        cells.add(tuple(placed["to"]))
    for obj in data.objects:
        if obj.get("sprite") != "SPRITE_BOULDER":
            cells.add((obj["x"], obj["y"]))
    return cells


def _static_for(data, moving_id, boulders_only):
    cells = set()
    for item in data.objects:
        if item["id"] == moving_id:
            continue
        if boulders_only and item.get("sprite") != "SPRITE_BOULDER":
            continue
        cells.add((item["x"], item["y"]))
    return cells


def _place_switch(data, player, switch, required):
    """Trainers are fought aside. A failed all-object search retries with boulders only."""
    goal = (switch["x"], switch["y"])
    opened = block_cells(switch["block"], data.padding)
    for boulders_only in (False, True):
        for obj in data.objects:
            if not is_pushable(obj):
                continue
            path, end, _states = solve_switch(
                data, player, (obj["x"], obj["y"]), goal,
                _static_for(data, obj["id"], boulders_only), opened,
            )
            if path:
                return {
                    "set": True, "pushes": path, "player": list(end), "flag": switch["event"],
                    "boulder": [obj["x"], obj["y"]], "to": list(goal), "id": obj["id"],
                    "ignored_objects": boulders_only,
                }
    if not required:
        return {"set": False, "pushes": [], "player": list(player), "flag": None, "boulder": None}
    raise ProtocolError(
        data.name + " has no pushable boulder that can reach switch " + switch["event"]
        + " at " + str(goal) + " (" + STORY_LINE + ", " + PUSH_LINE + ")"
    )


def _via_third_floor(second, third, player, occupied, opened):
    authored = _all_boulders(second)
    boulders = _all_boulders(third)
    best = None
    for up in second.warps:
        dest = up.get("destination") or {}
        if dest.get("map") != "VICTORY_ROAD_3F":
            continue
        up_path = walk_cells(second, player, (up["x"], up["y"]), occupied, opened)
        if up_path is None:
            continue
        arrived = warp_by_index(third, dest["warp_index"])
        start = warp_arrival(third, arrived)
        for back in third.warps:
            if back["id"] == arrived["id"]:
                continue
            back_dest = back.get("destination") or {}
            if back_dest.get("map") != "VICTORY_ROAD_2F":
                continue
            back_path = walk_cells(third, start, (back["x"], back["y"]), boulders)
            ignored = False
            if back_path is None:
                back_path = walk_cells(third, start, (back["x"], back["y"]), set())
                ignored = back_path is not None
            if back_path is None:
                continue
            landed = warp_arrival(second, warp_by_index(second, back_dest["warp_index"]))
            for door in second.warps:
                if (door.get("destination") or {}).get("kind") != "last_outdoor_map":
                    continue
                out_path = walk_cells(second, landed, (door["x"], door["y"]), authored)
                if out_path is None:
                    continue
                score = (1 if ignored else 0, len(up_path) + len(back_path) + len(out_path))
                if best is not None and score >= best["score"]:
                    continue
                best = {
                    "score": score,
                    "up": up, "up_path": up_path, "third_entry": start, "back": back,
                    "back_path": back_path, "ignored_objects": ignored, "east_entry": landed,
                    "outdoor": door, "out_path": out_path,
                }
    if best is None:
        raise ProtocolError(
            "Victory Road 3F pocket does not return to a 2F outdoor warp ("
            + STORY_LINE + ", " + PUSH_LINE + ")"
        )
    return best


def _north_to_lobby(maps, start):
    route = maps["Route23"]
    plateau = maps["IndigoPlateau"]
    blocked = {(obj["x"], obj["y"]) for obj in route.objects}
    goals = []
    for x in range(route.width):
        projected = project_connection(route, x, 0, "up", plateau)
        if projected is None:
            continue
        if land_surface(route.terrain(x, 0)) and land_surface(plateau.terrain(*projected)):
            goals.append((x, 0, projected))
    if not goals:
        raise ProtocolError("Route 23 has no north land connection to Indigo Plateau (" + CONNECTION_LINE + ")")
    best = None
    for x, y, projected in goals:
        path = walk_cells(route, tuple(start), (x, y), blocked)
        ignored = False
        if path is None:
            path = walk_cells(route, tuple(start), (x, y), set())
            ignored = path is not None
        if path is None:
            continue
        if best is None or len(path) < len(best["path"]):
            best = {"path": path, "edge": (x, y), "projected": projected, "ignored_objects": ignored}
    if best is None:
        raise ProtocolError("Route 23 cannot walk from the Victory Road exit to Indigo Plateau (" + CONNECTION_LINE + ")")
    plateau_blocked = {(obj["x"], obj["y"]) for obj in plateau.objects}
    lobby_warp = None
    plateau_walk = None
    for warp in plateau.warps:
        if (warp.get("destination") or {}).get("map") != "INDIGO_PLATEAU_LOBBY":
            continue
        path = walk_cells(plateau, best["projected"], (warp["x"], warp["y"]), plateau_blocked)
        if path is None:
            path = walk_cells(plateau, best["projected"], (warp["x"], warp["y"]), set())
        if path is None:
            continue
        lobby_warp = warp
        plateau_walk = path
        break
    if lobby_warp is None:
        raise ProtocolError("Indigo Plateau has no walk from the Route 23 edge to the lobby warp")
    lobby = maps["IndigoPlateauLobby"]
    arrived = warp_by_index(lobby, lobby_warp["destination"]["warp_index"])
    cell = warp_arrival(lobby, arrived)
    return {
        "path": best["path"],
        "edge": best["edge"],
        "projected": best["projected"],
        "ignored_objects": best["ignored_objects"],
        "plateau_path": plateau_walk,
        "exit": {"map": "IndigoPlateau", "x": lobby_warp["x"], "y": lobby_warp["y"], "warp": lobby_warp["id"]},
        "lobby": {"map": "IndigoPlateauLobby", "x": cell[0], "y": cell[1], "warp": arrived["id"]},
    }


def _emit_pushes(data, player, pushes, boulder_from):
    commands = []
    cursor = tuple(player)
    blocks = set()
    for obj in data.objects:
        if obj.get("sprite") == "SPRITE_BOULDER" and [obj["x"], obj["y"]] == list(boulder_from):
            continue
        blocks.add((obj["x"], obj["y"]))
    box = tuple(boulder_from)
    for push in pushes:
        behind = tuple(push["player"])
        blocks.discard(box)
        if cursor != behind:
            path = walk_cells(data, cursor, behind, blocks)
            if path is None:
                raise ProtocolError(data.name + " cannot reach the boulder to push (" + PUSH_LINE + ")")
            commands.extend(_presses(path))
        commands.append({"op": "push", "direction": push["direction"]})
        box = tuple(push["to"])
        blocks.add(box)
        cursor = tuple(push["from"])
    return commands


def plan_victory():
    index = load_index()
    road, route23 = story_victory()
    names = ["VictoryRoad1F", "VictoryRoad2F", "VictoryRoad3F", "Route23", "IndigoPlateau", "IndigoPlateauLobby"]
    maps = {name: load_map(name, index) for name in names}
    route = maps["Route23"]
    door = next(warp for warp in route.warps if (warp.get("destination") or {}).get("map") == "VICTORY_ROAD_1F")
    first = maps["VictoryRoad1F"]
    arrival = warp_by_index(first, door["destination"]["warp_index"])
    player = warp_arrival(first, arrival)
    switch1 = next(item for item in road["switches"] if item["map"] == "VictoryRoad1F")
    one = _place_switch(first, player, switch1, False)
    stair = next(warp for warp in first.warps if (warp.get("destination") or {}).get("map") == "VICTORY_ROAD_2F")
    occupied = _boulder_cells(first, one)
    extra = block_cells(switch1["block"], first.padding) if one["set"] else ()
    walk = walk_cells(first, tuple(one["player"]), (stair["x"], stair["y"]), occupied, extra)
    if walk is None and one["set"]:
        one = {"set": False, "pushes": [], "player": list(player), "flag": None, "boulder": None}
        occupied = _boulder_cells(first, one)
        walk = walk_cells(first, player, (stair["x"], stair["y"]), occupied)
    if walk is None:
        raise ProtocolError("Victory Road 1F cannot reach the stair to 2F (" + STORY_LINE + ", " + PUSH_LINE + ")")
    floors = [{
        "map": "VictoryRoad1F",
        "entry": list(player),
        "switch": one,
        "exit_warp": stair["id"],
        "path": walk,
        "flag_cleared_on_next_floor": "EVENT_VICTORY_ROAD_1_BOULDER_ON_SWITCH",
        "clear_source": SWITCH_CLEAR_LINE,
    }]
    second = maps["VictoryRoad2F"]
    arrived = warp_by_index(second, stair["destination"]["warp_index"])
    player = warp_arrival(second, arrived)
    switch = next(item for item in road["switches"] if item["event"] == "EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH1")
    placed = _place_switch(second, player, switch, True)
    opened = block_cells(switch["block"], second.padding)
    third = maps["VictoryRoad3F"]
    via = _via_third_floor(second, third, tuple(placed["player"]), _boulder_cells(second, placed), opened)
    floors.append({
        "map": "VictoryRoad2F",
        "entry": list(player),
        "switch": placed,
        "opened": opened,
        "exit_warp": via["up"]["id"],
        "path": via["up_path"],
        "note": "1F switch flag is cleared on this floor load",
    })
    floors.append({
        "map": "VictoryRoad3F",
        "entry": list(via["third_entry"]),
        "exit_warp": via["back"]["id"],
        "entry_warp": None,
        "path": via["back_path"],
        "ignored_objects": via["ignored_objects"],
        "note": "east pocket joins the 2F east stairs; the 3F switch and hole are not on this exit",
    })
    east_warp = via["outdoor"]
    outdoor = warp_by_index(route, east_warp["destination"]["warp_index"])
    outdoor_cell = warp_arrival(route, outdoor)
    north = _north_to_lobby(maps, outdoor_cell)
    floors.append({
        "map": "VictoryRoad2F",
        "entry": list(via["east_entry"]),
        "exit_warp": east_warp["id"],
        "path": via["out_path"],
        "route23_reset": list(route23["reset_events"]),
        "reset_source": ROUTE23_RESET_LINE,
    })
    commands = []
    if one["set"]:
        commands.append({"op": "field", "move": "strength"})
        commands.extend(_emit_pushes(first, floors[0]["entry"], one["pushes"], one["boulder"]))
    commands.extend(_presses(walk))
    commands.append({"op": "field", "move": "strength"})
    commands.extend(_emit_pushes(second, floors[1]["entry"], placed["pushes"], placed["boulder"]))
    commands.extend(_presses(via["up_path"]))
    commands.extend(_presses(via["back_path"]))
    commands.extend(_presses(via["out_path"]))
    commands.extend(_presses(north["path"]))
    commands.append("press up")
    commands.append("wait 4")
    commands.extend(_presses(north["plateau_path"]))
    return {
        "phase": "victory-road",
        "door": {"map": "Route23", "x": door["x"], "y": door["y"], "warp": door["id"]},
        "floors": floors,
        "route23": {
            "entry": list(outdoor_cell),
            "path": north["path"],
            "edge": list(north["edge"]),
            "projected": list(north["projected"]),
            "plateau_path": north["plateau_path"],
            "exit": north["exit"],
            "guards_stay_south": True,
        },
        "lobby": north["lobby"],
        "flags_at_exit_door": [placed["flag"]],
        "commands": commands,
        "third_entry_warp_id": warp_by_index(third, via["up"]["destination"]["warp_index"])["id"],
    }


class _VictoryPhase:
    name = "victory-road"

    def plan(self):
        return plan_victory()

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
            "phase": self.name,
            "user": produced["user"],
            "lobby": produced["plan"]["lobby"],
            "flags": produced["plan"]["flags_at_exit_door"],
        })
        journey.checkpoint(phase_exit(self.name))


VICTORY_PHASE = _VictoryPhase()
