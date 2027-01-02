"""Silph Co. and Sabrina plans for the journey driver.

Player coordinates are the unpadded pokered grid (wXCoord/wYCoord). A locked
Card Key door occupies its whole 2x2 block. Pad pairs come from the shipped
map JSON. The elevator cabin's UNUSED_MAP_ED warps stay as written; the floor
each button returns to is the silphStory elevator table.
"""

from collections import deque
import json
from pathlib import Path

from tools.harness.protocol import ProtocolError

PHASES = ("silph-co", "sabrina")
_ROOT = Path(__file__).resolve().parents[2]
_CACHE = {}
_DELTAS = ((0, -1), (0, 1), (-1, 0), (1, 0))
_FACING = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
_LEG_ORDER = (
    "card-key-approach",
    "card-key-corridor",
    "card-key-return",
    "floor5-return",
    "floor3-door",
    "floor3-pad",
    "giovanni-door-approach",
    "giovanni-trigger",
    "president-approach",
)


def _missing(path):
    raise ProtocolError("missing data: " + str(path))


def _text(path):
    if not path.is_file():
        _missing(path)
    return path.read_text(encoding="utf-8")


def _json(path):
    try:
        return json.loads(_text(path))
    except ProtocolError:
        raise
    except json.JSONDecodeError as error:
        raise ProtocolError("missing data: " + str(path)) from error


def _slice(text, start, end, label):
    if start not in text or end not in text:
        raise ProtocolError("missing data: " + label)
    return text.split(start, 1)[1].split(end, 1)[0]


def _item_id(items_text, symbol):
    needle = '["' + symbol + '"] = "'
    if needle not in items_text:
        raise ProtocolError("missing data: item " + symbol)
    return items_text.split(needle, 1)[1].split('"', 1)[0]


def _literal(text, needle, label):
    if needle not in text:
        raise ProtocolError("missing data: " + label)
    return needle


class Floor:
    def __init__(self, data):
        self.name = data["name"]
        self.zone = data["id"]
        self.constant = data["source_map_constant"]
        self.collision = data["collision"]
        self.warps = list(data["events"]["warps"])
        self.objects = list(data["events"]["objects"])
        self.by_index = {warp["source_index"]: warp for warp in self.warps}
        self.object_at = {(obj["x"], obj["y"]): obj for obj in self.objects}

    def solid(self, x, y):
        if y < 0 or x < 0 or y >= len(self.collision) or x >= len(self.collision[0]):
            return True
        return self.collision[y][x] != 0


def _observation(state):
    if not isinstance(state, dict):
        raise ProtocolError("game state differs")
    zone = state.get("zone_id")
    player = state.get("player")
    session = state.get("session")
    if not isinstance(zone, str) or not isinstance(player, dict) or not isinstance(session, dict):
        raise ProtocolError("game state differs")
    x, y = player.get("x"), player.get("y")
    if type(x) is not int or type(y) is not int or isinstance(x, bool) or isinstance(y, bool):
        raise ProtocolError("game state differs")
    flags = session.get("flags")
    quest = flags.get("quest") if isinstance(flags, dict) else None
    if quest == []:
        quest = {}
    if not isinstance(quest, dict) or any(
            not isinstance(key, str) or type(value) is not bool for key, value in quest.items()):
        raise ProtocolError("game state differs")
    inventory = session.get("inventory")
    slots = inventory.get("slots") if isinstance(inventory, dict) else None
    if not isinstance(slots, list):
        raise ProtocolError("game state differs")
    quantities = {}
    for slot in slots:
        if not isinstance(slot, dict) or not isinstance(slot.get("id"), str):
            raise ProtocolError("game state differs")
        quantity = slot.get("quantity")
        if type(quantity) is not int or isinstance(quantity, bool) or quantity < 0:
            raise ProtocolError("game state differs")
        quantities[slot["id"]] = quantities.get(slot["id"], 0) + quantity
    return {"zone_id": zone, "x": x, "y": y, "flags": quest, "quantities": quantities}


def _bfs(start, goals, blocked):
    goals = set(goals)
    if start in goals:
        return [start]
    previous = {start: None}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for dx, dy in _DELTAS:
            nxt = (current[0] + dx, current[1] + dy)
            if nxt in previous or blocked(nxt):
                continue
            previous[nxt] = current
            if nxt in goals:
                path = [nxt]
                while current is not None:
                    path.append(current)
                    current = previous[current]
                path.reverse()
                return path
            queue.append(nxt)
    return None


def _neighbors(x, y, blocked):
    found = []
    for dx, dy in _DELTAS:
        cell = (x + dx, y + dy)
        if not blocked(cell):
            found.append(cell)
    return found


class Plan:
    def __init__(self, pads, elevator, doors, steps, sabrina_steps, actors, required, sabrina_required, zones):
        self.pads = pads
        self.elevator = elevator
        self.doors = doors
        self.steps = steps
        self.sabrina_steps = sabrina_steps
        self.actors = actors
        self.required_trainers = required
        self.sabrina_trainers = sabrina_required
        self._zones = zones
        self._door_cells = []
        for door in doors:
            cells = {(door["x"] * 2 + dx, door["y"] * 2 + dy) for dx in (0, 1) for dy in (0, 1)}
            self._door_cells.append((door, cells))
        self._visits = {}
        for step in steps:
            self._visits.setdefault((step["map"], step["x"], step["y"]), []).append(tuple(step["open_doors"]))
        self.silph_flags = (
            "EVENT_SILPH_CO_3_UNLOCKED_DOOR2",
            "EVENT_SILPH_CO_11_UNLOCKED_DOOR",
            actors["rival"]["flag"],
            actors["lapras"]["flag"],
            actors["giovanni"]["flag"],
            actors["president"]["flag"],
        ) + tuple(trainer["flag"] for trainer in required if trainer["flag"])
        self.sabrina_flags = tuple(actors["sabrina"]["flags"]) + tuple(
            trainer["flag"] for trainer in sabrina_required if trainer["flag"])

    def reaches(self, map_name, x, y, steps=None):
        return any(step["map"] == map_name and step["x"] == x and step["y"] == y
                   for step in (self.steps if steps is None else steps))

    def reaches_adjacent(self, map_name, x, y, steps=None):
        return any(step["map"] == map_name and abs(step["x"] - x) + abs(step["y"] - y) == 1
                   for step in (self.steps if steps is None else steps))

    def require_state(self, observation):
        state = _observation(observation)
        if any(state["flags"].get(door["flag"]) and state["quantities"].get("cardKey", 0) < 1
               for door in self.doors):
            raise ProtocolError("game state differs")
        if state["flags"].get("EVENT_GOT_TM46") and state["quantities"].get("tm46", 0) < 1:
            raise ProtocolError("game state differs")
        file_name = self._zones.get(state["zone_id"])
        if file_name:
            for door, cells in self._door_cells:
                if door["map"] == file_name and (state["x"], state["y"]) in cells and not state["flags"].get(door["flag"]):
                    raise ProtocolError("game state differs")
            visits = self._visits.get((file_name, state["x"], state["y"]))
            if visits:
                common = set(visits[0])
                for visit in visits[1:]:
                    common &= set(visit)
                if any(not state["flags"].get(flag) for flag in common):
                    raise ProtocolError("game state differs")
        return state

    def pending(self, observation, phase):
        state = self.require_state(observation)
        missing = []
        if phase == "silph-co":
            if state["quantities"].get(self.actors["card_key"]["item"], 0) < 1:
                missing.append(self.actors["card_key"]["item"])
            missing.extend(flag for flag in self.silph_flags if not state["flags"].get(flag))
        elif phase == "sabrina":
            if state["quantities"].get(self.actors["sabrina"]["item"], 0) < 1 or not state["flags"].get("EVENT_GOT_TM46"):
                missing.append(self.actors["sabrina"]["item"])
            missing.extend(flag for flag in self.sabrina_flags if not state["flags"].get(flag))
        else:
            raise ProtocolError("missing data: phase " + str(phase))
        return missing

    def complete(self, observation, phase):
        return not self.pending(observation, phase)


def _step(map_name, x, y, doors, kind, **extra):
    row = {"map": map_name, "x": x, "y": y, "open_doors": tuple(sorted(doors)), "kind": kind}
    row.update(extra)
    return row


def _sight(floor, trainer):
    span = trainer.get("sight_range_cells") or 0
    delta = _FACING.get(trainer.get("facing_source"))
    if type(span) is not int or isinstance(span, bool) or span <= 0 or delta is None:
        return []
    cells = []
    for distance in range(1, span + 1):
        cell = (trainer["x"] + delta[0] * distance, trainer["y"] + delta[1] * distance)
        if floor.solid(*cell):
            break
        cells.append(cell)
    return cells


def _load_floors(directory, names):
    floors = {}
    for name in names:
        path = directory / (name + ".json")
        data = _json(path)
        floor = Floor(data)
        floors[floor.name] = floor
        floors[floor.constant] = floor
    return floors


def _pads_of(floors, constants, inert_ids):
    pads = []
    for constant in constants:
        floor = floors[constant]
        for warp in floor.warps:
            dest = warp["destination"]
            kind = "inert" if warp["id"] in inert_ids else "warp"
            dest_constant = dest.get("map")
            # LAST_MAP has no map name. UNUSED_MAP_ED is the cabin's written
            # destination and is not a floor the pad graph can enter.
            if dest.get("kind") == "last_outdoor_map" or dest_constant not in floors:
                if dest.get("kind") != "last_outdoor_map" and not dest_constant:
                    raise ProtocolError("missing data: warp destination " + warp["id"])
                pads.append({
                    "id": warp["id"], "map": constant, "file": floor.name, "source_index": warp["source_index"],
                    "x": warp["x"], "y": warp["y"],
                    "dest_map": None if dest.get("kind") == "last_outdoor_map" else dest_constant,
                    "dest_warp_index": dest.get("warp_index"),
                    "dest_x": None, "dest_y": None, "kind": "exit" if kind != "inert" else "inert",
                })
                continue
            dest_floor = floors[dest_constant]
            dest_warp = dest_floor.by_index.get(dest["warp_index"])
            if dest_warp is None:
                raise ProtocolError("missing data: warp " + warp["id"])
            pads.append({
                "id": warp["id"], "map": constant, "file": floor.name, "source_index": warp["source_index"],
                "x": warp["x"], "y": warp["y"], "dest_map": dest_constant,
                "dest_warp_index": dest["warp_index"], "dest_x": dest_warp["x"], "dest_y": dest_warp["y"],
                "kind": kind,
            })
    return pads


def _elevator_rows(scenes, floors):
    rows = []
    for row in scenes["elevator"]:
        floor = floors[row["map_id"].split(":", 1)[1]]
        ordered = sorted(floor.warps, key=lambda warp: warp["source_index"])
        byte = row["source_warp_byte"]
        if type(byte) is not int or byte < 0 or byte >= len(ordered):
            raise ProtocolError("missing data: elevator " + floor.constant)
        warp = ordered[byte]
        dest = row["destination"]
        if (warp["x"], warp["y"]) != (dest["x"], dest["y"]):
            raise ProtocolError("game state differs")
        cabin = floors["SILPH_CO_ELEVATOR"].by_index[1]
        rows.append({
            "floor": row["floor"], "map": floor.constant, "file": floor.name,
            "source_warp_byte": byte, "x": dest["x"], "y": dest["y"],
            "cabin_x": cabin["x"], "cabin_y": cabin["y"],
        })
    return rows


def _door_rows(scenes):
    doors = []
    for group in scenes["doors"].values():
        for door in group:
            doors.append({
                "id": door["id"], "map": door["map"], "x": door["x"], "y": door["y"],
                "flag": door["flag"], "closed_block": door["closed_block"], "open_block": door["open_block"],
            })
    return doors


def _blocked_rects(doors, map_name):
    rects = []
    for door in doors:
        if door["map"] == map_name:
            rects.append((door["x"], door["y"]))
    return rects


def _in_rect(x, y, rects):
    return any(bx * 2 <= x <= bx * 2 + 1 and by * 2 <= y <= by * 2 + 1 for bx, by in rects)


def _warp_lookup(floor, inert):
    found = {}
    for warp in floor.warps:
        if warp["id"] not in inert:
            found[(warp["x"], warp["y"])] = warp
    return found


def _land(floors, warp):
    dest = warp["destination"]
    if dest.get("kind") == "last_outdoor_map" or dest.get("map") not in floors:
        return None
    dest_floor = floors[dest["map"]]
    dest_warp = dest_floor.by_index.get(dest["warp_index"])
    if dest_warp is None:
        return None
    return dest_floor, dest_warp


def _append_path(steps, floor, path, doors, skip_first):
    for cell in path[1:] if skip_first else path:
        steps.append(_step(floor.name, cell[0], cell[1], doors, "walk"))


def _connect(steps, floors, doors_by_map, inert, target_floor, tx, ty, doors, actors):
    here = steps[-1]
    if (here["map"], here["x"], here["y"]) == (target_floor.name, tx, ty):
        return
    floor = floors[here["map"]]
    if floor.name == target_floor.name:
        warp = _warp_lookup(floor, inert).get((tx, ty))
        if warp is None or abs(here["x"] - tx) + abs(here["y"] - ty) != 1:
            raise ProtocolError("missing data: no pad continues " + target_floor.name)
        landed = _land(floors, warp)
        if landed is None:
            raise ProtocolError("missing data: no pad continues " + target_floor.name)
        dest_floor, dest_warp = landed
        back = _land(floors, dest_warp)
        if back is None or back[0].name != floor.name or (back[1]["x"], back[1]["y"]) != (tx, ty):
            raise ProtocolError("missing data: pad does not return to " + target_floor.name)
        steps.append(_step(floor.name, tx, ty, doors, "pad", dest_map=dest_floor.constant,
                           dest_x=dest_warp["x"], dest_y=dest_warp["y"], dest_warp=dest_warp["source_index"]))
        steps.append(_step(dest_floor.name, dest_warp["x"], dest_warp["y"], doors, "land"))
        steps.append(_step(dest_floor.name, dest_warp["x"], dest_warp["y"], doors, "pad",
                           dest_map=floor.constant, dest_x=tx, dest_y=ty, dest_warp=warp["source_index"]))
        steps.append(_step(floor.name, tx, ty, doors, "land"))
        return
    elevators = []
    for warp in floor.warps:
        if warp["id"] in inert or warp["destination"].get("map") != "SILPH_CO_ELEVATOR":
            continue
        if abs(warp["x"] - here["x"]) + abs(warp["y"] - here["y"]) == 1:
            elevators.append(warp)
    if len(elevators) == 1:
        row = next((item for item in floors["elevator"]
                    if item["file"] == target_floor.name and item["x"] == tx and item["y"] == ty), None)
        if row is not None:
            warp = elevators[0]
            landed = _land(floors, warp)
            steps.append(_step(floor.name, warp["x"], warp["y"], doors, "pad",
                               dest_map="SILPH_CO_ELEVATOR", dest_x=landed[1]["x"], dest_y=landed[1]["y"],
                               dest_warp=warp["destination"]["warp_index"]))
            steps.append(_step("SilphCoElevator", landed[1]["x"], landed[1]["y"], doors, "land"))
            steps.append(_step("SilphCoElevator", landed[1]["x"], landed[1]["y"], doors, "elevator",
                               floor=row["floor"], dest_map=target_floor.constant, dest_x=tx, dest_y=ty))
            steps.append(_step(target_floor.name, tx, ty, doors, "land"))
            return
    for warp in floor.warps:
        if warp["id"] in inert or abs(warp["x"] - here["x"]) + abs(warp["y"] - here["y"]) != 1:
            continue
        landed = _land(floors, warp)
        if landed is None or landed[0].name == "SilphCoElevator":
            continue
        try:
            walked = []
            _cross_into(walked, floors, doors_by_map, inert, floor, warp, target_floor, tx, ty, doors, actors)
        except ProtocolError:
            continue
        if walked:
            steps.extend(walked)
            return
    raise ProtocolError("missing data: no route from " + floor.name + " to " + target_floor.name)


def _cross_into(steps, floors, doors_by_map, inert, floor, warp, target_floor, tx, ty, doors, actors):
    dest_floor, dest_warp = _land(floors, warp)
    steps.append(_step(floor.name, warp["x"], warp["y"], doors, "pad", dest_map=dest_floor.constant,
                       dest_x=dest_warp["x"], dest_y=dest_warp["y"], dest_warp=dest_warp["source_index"]))
    steps.append(_step(dest_floor.name, dest_warp["x"], dest_warp["y"], doors, "land"))
    _walk_floor(steps, floors, doors_by_map, inert, dest_floor, (dest_warp["x"], dest_warp["y"]),
                target_floor, tx, ty, doors, actors)


def _walk_floor(steps, floors, doors_by_map, inert, floor, start, target_floor, tx, ty, doors, actors):
    exits = []
    for warp in floor.warps:
        if warp["id"] in inert or (warp["x"], warp["y"]) == start:
            continue
        landed = _land(floors, warp)
        if landed and landed[0].name == target_floor.name and (landed[1]["x"], landed[1]["y"]) == (tx, ty):
            exits.append(warp)
    if not exits:
        raise ProtocolError("missing data: no pad from " + floor.name + " to " + target_floor.name)
    rects = _blocked_rects(doors_by_map, floor.name)
    warp_cells = set(_warp_lookup(floor, inert))

    def blocked(cell, extra=()):
        if cell in extra or cell in floor.object_at or cell in warp_cells or _in_rect(cell[0], cell[1], rects):
            return True
        return floor.solid(*cell)

    cursor = start
    if floor.constant == actors["rival"]["map_constant"]:
        triggers = [tuple(point) for point in actors["rival"]["triggers"]]
        path = _bfs(cursor, triggers, lambda cell: blocked(cell))
        if path is None:
            raise ProtocolError("missing data: no route to the Silph rival")
        _append_path(steps, floor, path, doors, True)
        cursor = path[-1]
        lapras = actors["lapras"]
        goals = _neighbors(lapras["x"], lapras["y"], lambda cell: blocked(cell))
        path = _bfs(cursor, goals, lambda cell: blocked(cell))
        if path is None:
            raise ProtocolError("missing data: no route to Lapras")
        _append_path(steps, floor, path, doors, True)
        cursor = path[-1]
    exit_warp = exits[0]
    approaches = _neighbors(exit_warp["x"], exit_warp["y"], lambda cell: blocked(cell))
    path = _bfs(cursor, approaches, lambda cell: blocked(cell))
    if path is None:
        raise ProtocolError("missing data: no route to the pad leaving " + floor.name)
    _append_path(steps, floor, path, doors, True)
    landed = _land(floors, exit_warp)
    steps.append(_step(floor.name, exit_warp["x"], exit_warp["y"], doors, "pad",
                       dest_map=landed[0].constant, dest_x=landed[1]["x"], dest_y=landed[1]["y"],
                       dest_warp=exit_warp["destination"]["warp_index"]))
    steps.append(_step(target_floor.name, tx, ty, doors, "land"))


def _route(floors, scenes, route, inert, actors):
    doors = _door_rows(scenes)
    steps = []
    open_doors = set()
    for label in _LEG_ORDER:
        leg = route["routes"][label]
        open_doors.update(leg.get("requires_doors") or ())
        target = floors[leg["map"]]
        tx, ty = leg["start"]
        if not steps:
            steps.append(_step(target.name, tx, ty, open_doors, "walk"))
        else:
            _connect(steps, floors, doors, inert, target, tx, ty, set(open_doors), actors)
            if (steps[-1]["map"], steps[-1]["x"], steps[-1]["y"]) != (target.name, tx, ty):
                raise ProtocolError("missing data: " + label + " does not continue")
        for move in leg["steps"]:
            steps.append(_step(target.name, move["to"][0], move["to"][1], open_doors, "walk"))
    return doors, steps


def _sabrina(floors, route, actors):
    gym = floors["SAFFRON_GYM"]
    chain = route["saffron_gym_in"]
    if not chain:
        raise ProtocolError("missing data: saffron_gym_in")
    warp_cells = {(warp["x"], warp["y"]) for warp in gym.warps}

    def blocked(cell):
        return cell in gym.object_at or cell in warp_cells or gym.solid(*cell)

    steps = []
    start_warp = gym.by_index.get(1)
    if start_warp is None:
        raise ProtocolError("missing data: Saffron Gym entrance")
    cursor = (start_warp["x"], start_warp["y"])
    steps.append(_step(gym.name, cursor[0], cursor[1], (), "land"))
    for index in chain:
        warp = gym.by_index.get(index)
        if warp is None:
            raise ProtocolError("missing data: Saffron Gym warp " + str(index))
        approaches = _neighbors(warp["x"], warp["y"], blocked)
        path = _bfs(cursor, approaches, blocked)
        if path is None:
            raise ProtocolError("missing data: no path to Saffron Gym warp " + str(index))
        _append_path(steps, gym, path, (), True)
        landed = _land(floors, warp)
        if landed is None or landed[0].name != gym.name:
            raise ProtocolError("missing data: Saffron Gym warp " + str(index))
        steps.append(_step(gym.name, warp["x"], warp["y"], (), "pad", dest_map="SAFFRON_GYM",
                           dest_x=landed[1]["x"], dest_y=landed[1]["y"], dest_warp=warp["destination"]["warp_index"]))
        cursor = (landed[1]["x"], landed[1]["y"])
        steps.append(_step(gym.name, cursor[0], cursor[1], (), "land"))
    sabrina = actors["sabrina"]
    preferred = (sabrina["x"], sabrina["y"] + 1)
    goals = [preferred] if not blocked(preferred) else _neighbors(sabrina["x"], sabrina["y"], blocked)
    path = _bfs(cursor, goals, blocked)
    if path is None:
        raise ProtocolError("missing data: no path to Sabrina")
    _append_path(steps, gym, path, (), True)
    return steps


def _required(floors, trainers, steps, always):
    visited = {(step["map"], step["x"], step["y"]) for step in steps}
    required = []
    seen = set()
    for trainer in trainers.values():
        floor = floors.get(trainer.get("map_id", "").split(":", 1)[-1])
        if floor is None or not isinstance(floor, Floor):
            continue
        file_name = floor.name
        if not any((file_name, point[0], point[1]) in visited for point in _sight(floor, trainer)):
            continue
        if trainer["id"] in seen:
            continue
        seen.add(trainer["id"])
        required.append({
            "id": trainer["id"], "map": file_name, "x": trainer["x"], "y": trainer["y"],
            "flag": trainer.get("source_flag"), "sight": trainer.get("sight_range_cells") or 0,
        })
    for actor in always:
        if actor["id"] not in seen:
            seen.add(actor["id"])
            required.append({
                "id": actor["id"], "map": actor["map"], "x": actor["x"], "y": actor["y"],
                "flag": actor["flag"], "sight": 0,
            })
    return required


def _actors(root, floors, scenes, items_text, story, gym_events):
    def obj(floor_constant, object_id):
        floor = floors[floor_constant]
        found = next((item for item in floor.objects if item["id"] == object_id), None)
        if found is None:
            raise ProtocolError("missing data: " + object_id)
        return floor, found

    if "BIT_GOT_LAPRAS" not in story or "EVENT_BEAT_SILPH_CO_RIVAL" not in story:
        raise ProtocolError("missing data: silphStory flags")
    if "EVENT_GOT_MASTER_BALL" not in story or 'item = "masterBall"' not in story:
        raise ProtocolError("missing data: master ball gift")
    rival_floor, rival = obj("SILPH_CO_7F", "pokered:SILPH_CO_7F:objects:9")
    lapras_floor, lapras = obj("SILPH_CO_7F", "pokered:SILPH_CO_7F:objects:1")
    giovanni_floor, giovanni = obj("SILPH_CO_11F", scenes["giovanni"]["id"])
    president_floor, president = obj("SILPH_CO_11F", "pokered:SILPH_CO_11F:objects:1")
    card_floor, card = obj("SILPH_CO_5F", next(obj["id"] for obj in floors["SILPH_CO_5F"].objects if obj.get("extra") == ["CARD_KEY"] or (obj.get("extra") and "CARD_KEY" in obj["extra"])))
    sabrina_event = gym_events["pokered:SAFFRON_GYM:objects:1"]
    sabrina_floor, sabrina = obj("SAFFRON_GYM", "pokered:SAFFRON_GYM:objects:1")
    flags = list(sabrina_event["victory"]["flags"])
    reward = sabrina_event["reward"]["flag"]
    if reward not in flags:
        flags.append(reward)
    return {
        "card_key": {"id": card["id"], "map": card_floor.name, "map_constant": card_floor.constant,
                     "x": card["x"], "y": card["y"], "item": _item_id(items_text, "CARD_KEY"), "source_item": "CARD_KEY"},
        "rival": {"id": rival["id"], "map": rival_floor.name, "map_constant": rival_floor.constant,
                  "x": rival["x"], "y": rival["y"], "flag": "EVENT_BEAT_SILPH_CO_RIVAL",
                  "triggers": [(row["trigger"]["x"], row["trigger"]["y"]) for row in scenes["rival"]["variants"]]},
        "lapras": {"id": lapras["id"], "map": lapras_floor.name, "map_constant": lapras_floor.constant,
                   "x": lapras["x"], "y": lapras["y"], "flag": "BIT_GOT_LAPRAS", "species": "LAPRAS"},
        "giovanni": {"id": giovanni["id"], "map": giovanni_floor.name, "map_constant": giovanni_floor.constant,
                     "x": giovanni["x"], "y": giovanni["y"], "flag": "EVENT_BEAT_SILPH_CO_GIOVANNI",
                     "triggers": [(row["x"], row["y"]) for row in scenes["giovanni"]["triggers"]]},
        "president": {"id": president["id"], "map": president_floor.name, "map_constant": president_floor.constant,
                      "x": president["x"], "y": president["y"], "flag": "EVENT_GOT_MASTER_BALL",
                      "item": _item_id(items_text, "MASTER_BALL"), "source_item": "MASTER_BALL"},
        "sabrina": {"id": sabrina["id"], "map": sabrina_floor.name, "map_constant": sabrina_floor.constant,
                    "x": sabrina["x"], "y": sabrina["y"], "flags": flags, "flag": "EVENT_BEAT_SABRINA",
                    "item": sabrina_event["reward"]["item"], "source_item": "TM_PSYWAVE"},
    }


def load(root=None):
    root = Path(root) if root is not None else _ROOT
    key = str(root)
    if key in _CACHE:
        return _CACHE[key]
    saffron = root / "Source/data/midgameSaffron"
    names = ["SilphCo{}F".format(floor) for floor in range(1, 12)] + ["SilphCoElevator", "SaffronGym"]
    floors = _load_floors(saffron, names)
    scenes = _json(root / "Source/data/silphStory/scenes.json")["scenes"]
    route = _json(root / "tools/harness/scenarios/midgame/silph-fixed-routes.json")
    if "saffron_gym_in" not in route or "routes" not in route:
        raise ProtocolError("missing data: silph-fixed-routes.json")
    items = _text(root / "Source/data/items.lua")
    story = _text(root / "Source/game/silphStory.lua")
    gym_events = _json(root / "Source/data/midgameGymStory/events.json")["events"]
    trainers = _json(saffron / "trainers.json")["trainers"]
    inert = {row["id"] for row in scenes["inert_warps"]}
    constants = ["SILPH_CO_{}F".format(floor) for floor in range(1, 12)] + ["SILPH_CO_ELEVATOR", "SAFFRON_GYM"]
    pads = _pads_of(floors, constants, inert)
    elevator = _elevator_rows(scenes, floors)
    floors["elevator"] = elevator
    actors = _actors(root, floors, scenes, items, story, gym_events)
    doors, steps = _route(floors, scenes, route, inert, actors)
    sabrina_steps = _sabrina(floors, route, actors)
    required = _required(floors, trainers, steps, (actors["rival"], actors["giovanni"]))
    sabrina_required = _required(floors, trainers, sabrina_steps, (actors["sabrina"],))
    zones = {floor.zone: floor.name for floor in floors.values() if isinstance(floor, Floor)}
    plan = Plan(pads, elevator, doors, steps, sabrina_steps, actors, required, sabrina_required, zones)
    _CACHE[key] = plan
    return plan


def _phase(name):
    def run(self):
        plan = load()
        if plan.pending(getattr(self, "state", None), name):
            raise ProtocolError(name + " is not finished")
        return name
    return run


def install(cls):
    """Bind Silph and Sabrina checkers. Names outside PHASES keep the previous _run_phase."""
    if getattr(cls, "_m2_silph_installed", False):
        return
    for name in PHASES:
        setattr(cls, "_phase_" + name.replace("-", "_"), _phase(name))
    original = cls._run_phase

    def _run_phase(self, name, _original=original):
        if name in PHASES:
            return getattr(self, "_phase_" + name.replace("-", "_"))()
        return _original(self, name)

    cls._run_phase = _run_phase
    cls._m2_silph_installed = True
