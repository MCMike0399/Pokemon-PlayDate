"""Pokémon Mansion and Cinnabar Gym plans for the journey driver.

Player coordinates are the unpadded pokered grid. A statue switch toggles
EVENT_MANSION_SWITCH_ON, and each door block uses the facility gate quadrants:
$2d blocks its south row, $5f its east column, $54 its north row, and $0e is
open floor. Cinnabar Island clears the switch on entry. The gym quiz stands
one tile south of the machine, facing up.
"""

from collections import deque
import json
from pathlib import Path
import re

from tools.harness.protocol import ProtocolError

PHASES = ("mansion", "cinnabar-gym")
_ROOT = Path(__file__).resolve().parents[2]
_CACHE = {}
_DELTAS = ((0, -1), (0, 1), (-1, 0), (1, 0))
_FACING = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
_OPEN = 0x0E
_GATE = {0x2D: {(0, 1), (1, 1)}, 0x5F: {(1, 0), (1, 1)}, 0x54: {(0, 0), (1, 0)}}
_MANSION_FILES = ("PokemonMansion1F", "PokemonMansion2F", "PokemonMansion3F", "PokemonMansionB1F")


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


def _need(text, needle, label):
    if needle not in text:
        raise ProtocolError("missing data: " + label)
    return needle


def _item_id(items_text, symbol):
    needle = '["' + symbol + '"] = "'
    if needle not in items_text:
        raise ProtocolError("missing data: item " + symbol)
    return items_text.split(needle, 1)[1].split('"', 1)[0]


def quadrant_solid(block, x, y):
    pattern = _GATE.get(block)
    if pattern is None:
        return block != _OPEN
    return (x % 2, y % 2) in pattern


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


def _parse_mansion(text):
    chunk = _slice(text, "local MANSION", "local OPEN_FLOOR", "MANSION")
    parts = re.split(r'\["(pokered:POKEMON_MANSION_[^"]+)"\]\s*=\s*\{', chunk)
    floors = {}
    for index in range(1, len(parts), 2):
        body = parts[index + 1]
        doors = []
        for x, y, off, on in re.findall(
                r"door\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(0x[0-9a-fA-F]+)\s*,\s*(0x[0-9a-fA-F]+)\s*\)", body):
            doors.append({"x": int(x), "y": int(y), "off": int(off, 16), "on": int(on, 16)})
        switches = [(int(x), int(y)) for x, y in re.findall(r"x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)", body)]
        if not doors or not switches:
            raise ProtocolError("missing data: mansion " + parts[index])
        floors[parts[index]] = {"doors": doors, "switches": switches}
    if set(floors) != {"pokered:POKEMON_MANSION_1F", "pokered:POKEMON_MANSION_2F",
                       "pokered:POKEMON_MANSION_3F", "pokered:POKEMON_MANSION_B1F"}:
        raise ProtocolError("missing data: mansion floors")
    return floors


def _parse_holes(text):
    source = "pokered:POKEMON_MANSION_3F"
    chunk = _slice(text, '["' + source + '"]', "local B4_EXIT", "mansion holes")
    coords_text, landing_text = chunk.split("landings", 1)
    coords = [(int(x), int(y)) for x, y in re.findall(r"x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)", coords_text)]
    landings = re.findall(
        r'map\s*=\s*"(pokered:POKEMON_MANSION_[^"]+)"\s*,\s*entry\s*=\s*"(\w+)"\s*,\s*x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)',
        landing_text)
    if len(coords) != len(landings) or not coords:
        raise ProtocolError("missing data: mansion holes")
    holes = {}
    for (x, y), (_map_id, entry, lx, ly) in zip(coords, landings):
        # The key is the 3F tile the player falls through. entry is the landing file.
        holes[(source, x, y)] = {"map": entry, "x": int(lx), "y": int(ly)}
    return holes


def _parse_quiz(text):
    _need(text, "opponent = index + 2", "quiz opponent")
    _need(text, '"EVENT_CINNABAR_GYM_GATE" .. index .. "_UNLOCKED"', "quiz gate flag")
    _need(text, '"EVENT_BEAT_CINNABAR_GYM_TRAINER_" .. tostring(row.index - 2)', "gym trainer flag")
    _need(text, "[row.flag] = true, [row.gate] = true", "gym victory flags")
    quiz_chunk = _slice(text, "local QUIZ", "local GATES", "QUIZ")
    quizzes = []
    for x, y, index, answer in re.findall(
            r'x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)\s*,\s*index\s*=\s*(\d+)\s*,\s*answer\s*=\s*"(yes|no)"',
            quiz_chunk):
        quizzes.append({"x": int(x), "y": int(y), "index": int(index), "answer": answer})
    gate_chunk = _slice(text, "local GATES", "local function door", "GATES")
    gates = []
    for index, x, y, closed in re.findall(
            r"index\s*=\s*(\d+)\s*,\s*x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)\s*,\s*closed\s*=\s*(0x[0-9a-fA-F]+)",
            gate_chunk):
        gates.append({"index": int(index), "x": int(x), "y": int(y), "closed": int(closed, 16), "open": _OPEN})
    if [row["index"] for row in quizzes] != [1, 2, 3, 4, 5, 6]:
        raise ProtocolError("missing data: quiz rows")
    if [row["index"] for row in gates] != [1, 2, 3, 4, 5, 6]:
        raise ProtocolError("missing data: gym gates")
    return quizzes, gates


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


class Plan:
    def __init__(self, mansion, holes, steps, switches, secret_key, quizzes, gates, gym_steps, blaine, gym_door, trainers):
        self.mansion = mansion
        self.holes = holes
        self.steps = steps
        self.switches = switches
        self.secret_key = secret_key
        self.quizzes = quizzes
        self.gates = gates
        self.gym_steps = gym_steps
        self.blaine = blaine
        self.gym_door = gym_door
        self.gym_trainers = trainers
        self.mansion_flags = (secret_key["flag"],)
        self.gym_flags = tuple(blaine["flags"]) + tuple(trainer["flag"] for trainer in trainers if trainer["flag"])

    def door_block(self, map_id, x, y, switch_on):
        floor = self.mansion.get(map_id)
        if floor is None:
            raise ProtocolError("missing data: " + str(map_id))
        for door in floor["doors"]:
            if door["x"] == x and door["y"] == y:
                return door["on"] if switch_on else door["off"]
        return None

    def reaches_adjacent(self, map_name, x, y):
        return any(step["map"] == map_name and abs(step["x"] - x) + abs(step["y"] - y) == 1 for step in self.steps)

    def answer(self, index, choice, beaten=False):
        row = next((quiz for quiz in self.quizzes if quiz["index"] == index), None)
        if row is None or choice not in ("yes", "no"):
            raise ProtocolError("game state differs")
        gate = "EVENT_CINNABAR_GYM_GATE{}_UNLOCKED".format(index)
        trainer = "EVENT_BEAT_CINNABAR_GYM_TRAINER_{}".format(index)
        text_id = index + 2
        if choice == row["answer"]:
            return {"correct": True, "flag": gate, "gate": index, "trainer_flag": None, "battle": False}
        if beaten:
            # CoastStory.quizAnswer does not consult the trainer flag. Pokered
            # returns before the battle. Callers that need the shipped result
            # pass beaten and still receive the opponent the Lua names.
            return {"correct": False, "opponent": text_id, "text_id": text_id, "battle": True,
                    "trainer_flag": trainer, "gate": None, "win_sets": [trainer, gate], "loss_sets": [],
                    "shipped_ignores_beaten_flag": True}
        return {"correct": False, "opponent": text_id, "text_id": text_id, "battle": True,
                "trainer_flag": trainer, "gate": index, "win_sets": [trainer, gate], "loss_sets": []}

    def require_state(self, observation):
        state = _observation(observation)
        if state["flags"].get("EVENT_GOT_TM38") and state["quantities"].get(self.blaine["item"], 0) < 1:
            raise ProtocolError("game state differs")
        key = state["quantities"].get(self.secret_key["item"], 0)
        if state["zone_id"] == "pokered:CINNABAR_GYM" and key < 1:
            raise ProtocolError("game state differs")
        door = self.gym_door
        if (state["zone_id"] == door["zone"] and (state["x"], state["y"]) == (door["warp_x"], door["warp_y"])
                and key < 1):
            raise ProtocolError("game state differs")
        return state

    def pending(self, observation, phase):
        state = self.require_state(observation)
        missing = []
        if phase == "mansion":
            if state["quantities"].get(self.secret_key["item"], 0) < 1:
                missing.append(self.secret_key["item"])
        elif phase == "cinnabar-gym":
            if state["quantities"].get(self.secret_key["item"], 0) < 1:
                missing.append(self.secret_key["item"])
            if state["quantities"].get(self.blaine["item"], 0) < 1 or not state["flags"].get("EVENT_GOT_TM38"):
                missing.append(self.blaine["item"])
            missing.extend(flag for flag in self.gym_flags if not state["flags"].get(flag))
        else:
            raise ProtocolError("missing data: phase " + str(phase))
        return missing

    def complete(self, observation, phase):
        return not self.pending(observation, phase)


def _step(map_name, x, y, switch_on, kind, **extra):
    row = {"map": map_name, "x": x, "y": y, "switch_on": switch_on, "kind": kind}
    row.update(extra)
    return row


def _load_floor(path):
    return Floor(_json(path))


def _mansion_route(floors, mansion, holes, secret, start):
    by_zone = {floor.zone: floor for floor in floors.values()}
    file_of = {floor.zone: floor.name for floor in floors.values()}

    def walkable(name, x, y, switch_on):
        floor = floors[name]
        if (x, y) in floor.object_at:
            return False
        block = None
        for door in mansion[floor.zone]["doors"]:
            if door["x"] == x // 2 and door["y"] == y // 2:
                block = door["on"] if switch_on else door["off"]
                break
        if block is not None:
            return not quadrant_solid(block, x, y)
        return not floor.solid(x, y)

    def warp_land(name, x, y):
        warp = next((item for item in floors[name].warps if item["x"] == x and item["y"] == y), None)
        if warp is None:
            return None
        dest = warp["destination"]
        if dest.get("kind") == "last_outdoor_map":
            return "leave"
        dest_floor = by_zone.get("pokered:" + dest["map"])
        if dest_floor is None:
            raise ProtocolError("missing data: mansion warp " + warp["id"])
        dest_warp = dest_floor.by_index.get(dest["warp_index"])
        if dest_warp is None:
            raise ProtocolError("missing data: mansion warp " + warp["id"])
        return dest_floor.name, dest_warp["x"], dest_warp["y"]

    start_state = (start["map"], start["x"], start["y"], False)
    goal = (secret["map"], secret["x"], secret["y"])
    previous = {start_state: None}
    queue = deque([start_state])
    end = None
    while queue:
        name, x, y, switch_on = queue.popleft()
        if name == goal[0] and abs(x - goal[1]) + abs(y - goal[2]) == 1 and walkable(name, x, y, switch_on):
            end = (name, x, y, switch_on)
            break
        for sx, sy in mansion[floors[name].zone]["switches"]:
            if (x, y) == (sx, sy + 1) and walkable(name, x, y, switch_on):
                nxt = (name, x, y, not switch_on)
                if nxt not in previous:
                    previous[nxt] = (name, x, y, switch_on, "switch", sx, sy)
                    queue.append(nxt)
        for dx, dy in _DELTAS:
            nx, ny = x + dx, y + dy
            if not walkable(name, nx, ny, switch_on):
                continue
            hole = holes.get((floors[name].zone, nx, ny))
            if hole:
                nxt = (hole["map"], hole["x"], hole["y"], switch_on)
                kind = ("fall", nx, ny)
            else:
                landed = warp_land(name, nx, ny)
                if landed == "leave":
                    continue
                if landed is not None:
                    nxt = (landed[0], landed[1], landed[2], switch_on)
                    kind = ("warp", nx, ny)
                else:
                    nxt = (name, nx, ny, switch_on)
                    kind = ("walk", nx, ny)
            if nxt not in previous:
                previous[nxt] = (name, x, y, switch_on, kind[0], kind[1], kind[2])
                queue.append(nxt)
    if end is None:
        raise ProtocolError("missing data: no mansion route to the Secret Key")
    states = []
    cursor = end
    while cursor is not None:
        states.append(cursor)
        prior = previous[cursor]
        cursor = None if prior is None else prior[:4]
    states.reverse()
    steps = [_step(start["map"], start["x"], start["y"], False, "start")]
    for state in states[1:]:
        prior = previous[state]
        kind, fx, fy = prior[4], prior[5], prior[6]
        extra = {}
        if kind in ("warp", "fall"):
            extra["from_x"] = fx
            extra["from_y"] = fy
            extra["from_map"] = prior[0]
        if kind == "switch":
            extra["statue_x"] = fx
            extra["statue_y"] = fy
        steps.append(_step(state[0], state[1], state[2], state[3], kind, **extra))
    return steps


def _gym_route(gym, quizzes, gates, blaine):
    objects = gym.object_at
    warp_cells = {(warp["x"], warp["y"]) for warp in gym.warps}
    entrance = next(warp for warp in gym.warps if warp["source_index"] == 1)

    def walkable(x, y, open_gates):
        if (x, y) in objects or (x, y) in warp_cells:
            return False
        for gate in gates:
            if gate["x"] == x // 2 and gate["y"] == y // 2:
                block = gate["open"] if gate["index"] in open_gates else gate["closed"]
                return not quadrant_solid(block, x, y)
        return not gym.solid(x, y)

    start = (entrance["x"], entrance["y"], frozenset())
    previous = {start: None}
    queue = deque([start])
    end = None
    while queue:
        x, y, open_gates = queue.popleft()
        if abs(x - blaine["x"]) + abs(y - blaine["y"]) == 1 and walkable(x, y, open_gates):
            end = (x, y, open_gates)
            break
        for quiz in quizzes:
            if (x, y) == (quiz["x"], quiz["y"] + 1) and quiz["index"] not in open_gates and walkable(x, y, open_gates):
                nxt = (x, y, open_gates | {quiz["index"]})
                if nxt not in previous:
                    previous[nxt] = (x, y, open_gates, "quiz", quiz["index"])
                    queue.append(nxt)
        for dx, dy in _DELTAS:
            nx, ny = x + dx, y + dy
            if (nx, ny) == (entrance["x"], entrance["y"]) or not walkable(nx, ny, open_gates):
                continue
            nxt = (nx, ny, open_gates)
            if nxt not in previous:
                previous[nxt] = (x, y, open_gates, "walk", None)
                queue.append(nxt)
    if end is None:
        raise ProtocolError("missing data: no Cinnabar Gym route to Blaine")
    states = []
    cursor = end
    while cursor is not None:
        states.append(cursor)
        prior = previous[cursor]
        cursor = None if prior is None else prior[:3]
    states.reverse()
    steps = [_step(gym.name, start[0], start[1], False, "start", gates=())]
    for state in states[1:]:
        prior = previous[state]
        kind = prior[3]
        extra = {"gates": tuple(sorted(state[2]))}
        if kind == "quiz":
            extra["index"] = prior[4]
            extra["choice"] = next(quiz["answer"] for quiz in quizzes if quiz["index"] == prior[4])
        steps.append(_step(gym.name, state[0], state[1], False, kind, **extra))
    return steps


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


def load(root=None):
    root = Path(root) if root is not None else _ROOT
    key = str(root)
    if key in _CACHE:
        return _CACHE[key]
    coast = _text(root / "Source/game/coastStory.lua")
    items = _text(root / "Source/data/items.lua")
    _need(coast, "EVENT_MANSION_SWITCH_ON = true", "mansion switch reset")
    _need(coast, "BADGE_VOLCANO = true, EVENT_BEAT_BLAINE = true", "Blaine victory")
    _need(coast, 'flag = "EVENT_GOT_TM38"', "TM38")
    _need(coast, 'item = "tm38"', "TM38 item")
    mansion = _parse_mansion(coast)
    holes = _parse_holes(coast)
    quizzes, gates = _parse_quiz(coast)
    directory = root / "Source/data/zCoast"
    floors = {name: _load_floor(directory / (name + ".json")) for name in _MANSION_FILES}
    gym = _load_floor(directory / "CinnabarGym.json")
    island = _load_floor(directory / "CinnabarIsland.json")
    trainers = _json(directory / "trainers.json")["trainers"]
    secret_obj = next(obj for obj in floors["PokemonMansionB1F"].objects if obj["id"].endswith(":objects:8"))
    if "SECRET_KEY" not in secret_obj.get("extra", []):
        raise ProtocolError("missing data: Secret Key")
    secret = {"id": secret_obj["id"], "map": "PokemonMansionB1F", "x": secret_obj["x"], "y": secret_obj["y"],
              "item": _item_id(items, "SECRET_KEY"), "source_item": "SECRET_KEY",
              "flag": "PICKUP:" + secret_obj["id"]}
    mansion_warp = next(warp for warp in island.warps if warp["destination"].get("map") == "POKEMON_MANSION_1F")
    arrival = floors["PokemonMansion1F"].by_index[mansion_warp["destination"]["warp_index"]]
    steps = _mansion_route(floors, mansion, holes, secret,
                           {"map": "PokemonMansion1F", "x": arrival["x"], "y": arrival["y"]})
    blaine_row = trainers["pokered:CINNABAR_GYM:objects:1"]
    blaine = {"id": blaine_row["id"], "map": gym.name, "x": blaine_row["x"], "y": blaine_row["y"],
              "flags": ["EVENT_BEAT_BLAINE", "BADGE_VOLCANO", "EVENT_GOT_TM38"], "flag": "EVENT_BEAT_BLAINE",
              "item": "tm38", "source_item": "TM_FIRE_BLAST"}
    gym_steps = _gym_route(gym, quizzes, gates, blaine)
    gym_warp = next(warp for warp in island.warps if warp["destination"].get("map") == "CINNABAR_GYM")
    gym_door = {"zone": island.zone, "lock_x": 18, "lock_y": 4, "warp_x": gym_warp["x"], "warp_y": gym_warp["y"],
                "dest_index": gym_warp["destination"]["warp_index"], "item": secret["item"]}
    visited = {(step["x"], step["y"]) for step in gym_steps}
    gym_trainers = []
    for trainer in trainers.values():
        if trainer.get("map_id") != gym.zone:
            continue
        if trainer["id"] == blaine["id"]:
            continue
        if any(point in visited for point in _sight(gym, trainer)):
            gym_trainers.append({"id": trainer["id"], "map": gym.name, "x": trainer["x"], "y": trainer["y"],
                                 "flag": trainer.get("source_flag"), "sight": trainer.get("sight_range_cells") or 0})
    gym_trainers.append({"id": blaine["id"], "map": gym.name, "x": blaine["x"], "y": blaine["y"],
                         "flag": blaine["flag"], "sight": 0})
    switches = {zone: spec["switches"] for zone, spec in mansion.items()}
    plan = Plan(mansion, holes, steps, switches, secret, quizzes, gates, gym_steps, blaine, gym_door, gym_trainers)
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
    """Bind the Mansion and Cinnabar checkers. Other phase names keep the previous _run_phase."""
    if getattr(cls, "_m2_cinnabar_installed", False):
        return
    for name in PHASES:
        setattr(cls, "_phase_" + name.replace("-", "_"), _phase(name))
    original = cls._run_phase

    def _run_phase(self, name, _original=original):
        if name in PHASES:
            return getattr(self, "_phase_" + name.replace("-", "_"))()
        return _original(self, name)

    cls._run_phase = _run_phase
    cls._m2_cinnabar_installed = True
