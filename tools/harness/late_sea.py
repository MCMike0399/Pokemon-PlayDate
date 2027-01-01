"""Late-sea journey plans read from Source. Coordinates are computed, not copied.

Surf walks FieldTravel.surfSurface (fieldTravel.lua). Strength pushes follow the
two-bump player path (player.lua), not FieldTravel.push's unused movement byte.
A missing map, move, or boulder solution raises ProtocolError and names the file.
"""
from __future__ import annotations

import json
import re
from collections import deque
from pathlib import Path

from tools.harness.protocol import ProtocolError

REGISTERED_PHASES = (
    "surf-route19",
    "seafoam-strength",
    "route20-cinnabar",
    "route21-cinnabar",
    "victory-road",
)
ENTRY_SUFFIX = "-entry"
EXIT_SUFFIX = "-exit"
DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
BADGES = {"surf": "soul", "strength": "rainbow", "fly": "thunder"}
MACHINES = {"surf": "hm03", "strength": "hm04", "fly": "hm02"}
FIELD_BADGE_LINE = "Source/domain/fieldTravel.lua:6"
SURF_SURFACE_LINE = "Source/domain/fieldTravel.lua:123"
CONNECTION_LINE = "Source/world/sourceMaps.lua:1089"
PUSH_LINE = "Source/world/player.lua:327"
BOULDER_LINE = "Source/world/sourceActors.lua:122"
COAST_LINE = "Source/game/coastStory.lua:44"
STORY_LINE = "Source/data/endgame/story.json"
VISIBILITY_LINE = "Source/game/endgameStory.lua:40"
ROUTE23_RESET_LINE = "Source/game/endgameStory.lua:1085"
SWITCH_CLEAR_LINE = "Source/game/endgameStory.lua:1092"
STRENGTH_CLEAR_LINE = "Source/domain/fieldTravel.lua:80"


def repo_root():
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "Source/data/sourceMaps.json").is_file():
            return parent
    raise ProtocolError("Source/data/sourceMaps.json is not reachable from " + str(here))


def _root():
    return repo_root()


def phase_entry(name):
    _require_phase(name)
    return name + ENTRY_SUFFIX


def phase_exit(name):
    _require_phase(name)
    return name + EXIT_SUFFIX


def active_late_phases():
    """Order after Erika. Route 21 replaces Route 20 while that west sea is split."""
    from tools.harness.surf_journey import selected_cinnabar_name
    return ("surf-route19", "seafoam-strength", selected_cinnabar_name(), "victory-road")


def _require_phase(name):
    if name not in REGISTERED_PHASES:
        raise ProtocolError("late sea phase is not registered: " + str(name))


class MapData:
    def __init__(self, name, index, payload):
        self.name = name
        self.index = index
        self.payload = payload
        cells = payload["dimensions"]["cells"]
        self.width = cells[0]
        self.height = cells[1]
        self.padding = index.get("padding") or 0
        self.source_width = index.get("source_width") or (self.width - self.padding)
        self.tileset = payload["tileset"]["constant"]
        self.collision = payload["collision"]
        self.tile_ids = payload["tile_ids"]
        self.grids = payload["grids"]
        self.objects = payload["events"]["objects"]
        self.warps = payload["events"]["warps"]
        self.connections = payload.get("connections") or []

    def terrain(self, x, y):
        return self.grids[self.tile_ids[y][x] - 1]["terrain"]

    def blocked_cell(self, x, y):
        return self.collision[y][x] != 0


def load_index():
    path = _root() / "Source/data/sourceMaps.json"
    if not path.is_file():
        raise ProtocolError("missing map index: Source/data/sourceMaps.json")
    return json.loads(path.read_text())["maps"]


def load_map(name, index=None):
    index = index if index is not None else load_index()
    if name not in index:
        raise ProtocolError(
            "missing map " + name + " in Source/data/sourceMaps.json"
        )
    relative = index[name]["path"]
    path = _root() / "Source" / relative
    if not path.is_file():
        raise ProtocolError("missing map data: Source/" + relative)
    return MapData(name, index[name], json.loads(path.read_text()))


def load_json(relative):
    path = _root() / relative
    if not path.is_file():
        raise ProtocolError("missing data: " + relative)
    return json.loads(path.read_text())


def water_rules():
    data = load_json("Source/data/fieldTravel.json")
    tilesets = set(data["water_tilesets"])
    pairs = set()
    for pair in data["water_pairs"]:
        pairs.add((pair["tileset"], pair["a"], pair["b"]))
        pairs.add((pair["tileset"], pair["b"], pair["a"]))
    return tilesets, pairs


def surf_surface(terrain, tileset, water_tilesets):
    """FieldTravel.surfSurface. Foot values are the hex tiles in fieldTravel.lua."""
    if tileset not in water_tilesets:
        return False
    foot = terrain.get("foot_tile")
    if foot == 0x14:
        return True
    return tileset != "SHIP_PORT" and foot in (0x32, 0x48)


def land_surface(terrain):
    return bool(terrain.get("land_passable")) and not (
        terrain.get("water_candidate") and terrain.get("foot_tile") == 0x14
    )


def pair_blocked(tileset, origin, target, pairs):
    return (tileset, origin.get("foot_tile"), target.get("foot_tile")) in pairs


def project_connection(origin, x, y, direction, target_map):
    """sourceMaps.connection. Horizontal links are implemented there."""
    cardinal = {"up": "north", "down": "south", "left": "west", "right": "east"}
    edge = {
        "up": y == 0,
        "down": y == origin.height - 1,
        "left": x == 0,
        "right": x == origin.width - 1,
    }[direction]
    if not edge:
        return None
    header = next((item for item in origin.connections if item["direction"] == cardinal[direction]), None)
    if header is None:
        return None
    if header["target_header"] != target_map.name and header.get("target_map") not in {
        target_map.name,
        target_map.index.get("constant"),
    }:
        # The header names the destination. A caller that passed another map gets no step.
        if header["target_header"] != target_map.name:
            return None
    other = target_map
    adjustment = header["entry_lateral_adjustment_cells"]
    vertical = direction in ("up", "down")
    if vertical:
        tx = x - origin.padding + adjustment + other.padding
        ty = other.height - 1 if direction == "up" else 0
    else:
        tx = other.width - other.padding - 1 if direction == "left" else other.padding
        ty = y + adjustment
    if tx < other.padding or tx >= other.padding + other.source_width or ty < 0 or ty >= other.height:
        return None
    return tx, ty


def connection_target(origin, direction, index):
    cardinal = {"up": "north", "down": "south", "left": "west", "right": "east"}[direction]
    header = next((item for item in origin.connections if item["direction"] == cardinal), None)
    if header is None:
        return None
    return header["target_header"]


def is_pushable(obj):
    return obj.get("sprite") == "SPRITE_BOULDER" and obj.get("range_or_facing") == "BOULDER_MOVEMENT_BYTE_2"


def object_cells(data, predicate):
    return [(obj["x"], obj["y"]) for obj in data.objects if predicate(obj)]


def warp_by_index(data, index):
    """destination.warp_index is the 1-based Lua warp array index."""
    if type(index) is not int or isinstance(index, bool) or index < 1 or index > len(data.warps):
        raise ProtocolError(
            data.name + " warp index " + str(index) + " is absent (" + CONNECTION_LINE + ")"
        )
    return data.warps[index - 1]


def warp_arrival(data, warp):
    """Stand on the warp. A door advances one cell down when that cell is open."""
    x, y = warp["x"], warp["y"]
    below = y + 1
    if below < data.height and data.collision[below][x] == 0 and data.collision[y][x] != 0:
        return x, below
    return x, y


def require_field_move(party, flags, move):
    """The party member who knows the move, or a named error. Badges match fieldTravel.lua."""
    if move not in BADGES:
        raise ProtocolError("field move is not surf, strength, or fly: " + str(move))
    badge = BADGES[move]
    flag = "BADGE_" + badge.upper()
    if not flags.get(flag):
        raise ProtocolError(
            "field move " + move + " requires the " + badge + " badge (" + FIELD_BADGE_LINE + ")"
        )
    machine = MACHINES[move]
    for index, mon in enumerate(party or [], 1):
        moves = mon.get("moves") or []
        if move in moves:
            return {
                "party_index": index,
                "species": mon.get("species"),
                "move": move,
                "badge": flag,
                "machine": machine,
            }
    raise ProtocolError(
        "field move " + move + " is not known by the party; " + machine
        + " has not been taught (" + FIELD_BADGE_LINE + ")"
    )


def _lua_extract(text, name):
    match = re.search(r"local\s+" + name + r"\s*(?:<const>)?\s*=\s*\{", text)
    if not match:
        raise ProtocolError("missing Lua table " + name + " in Source/game/coastStory.lua")
    start = match.end() - 1
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise ProtocolError("unclosed Lua table " + name + " in Source/game/coastStory.lua")


def _parse_lua_table(source):
    """Parse the coast-story tables: strings, numbers, bools, and nested tables."""
    index = 0

    def skip():
        nonlocal index
        while index < len(source):
            if source.startswith("--", index):
                end = source.find("\n", index)
                index = len(source) if end < 0 else end + 1
                continue
            if source[index].isspace():
                index += 1
                continue
            break

    def parse_string():
        nonlocal index
        quote = source[index]
        index += 1
        chars = []
        while index < len(source) and source[index] != quote:
            chars.append(source[index])
            index += 1
        index += 1
        return "".join(chars)

    def parse_value():
        nonlocal index
        skip()
        if source[index] == "{":
            return parse_table()
        if source[index] in "\"'":
            return parse_string()
        if source.startswith("true", index):
            index += 4
            return True
        if source.startswith("false", index):
            index += 5
            return False
        if source.startswith("nil", index):
            index += 3
            return None
        start = index
        if source[index] in "-0123456789":
            index += 1
            while index < len(source) and source[index] in "0123456789":
                index += 1
            return int(source[start:index])
        while index < len(source) and (source[index].isalnum() or source[index] == "_"):
            index += 1
        return source[start:index]

    def parse_table():
        nonlocal index
        index += 1
        rows = []
        keyed = False
        while True:
            skip()
            if source[index] == "}":
                index += 1
                break
            if source[index] == "[":
                index += 1
                key = parse_value()
                skip()
                if source[index] != "]":
                    raise ProtocolError("broken Lua key in coast story")
                index += 1
                skip()
                if source[index] != "=":
                    raise ProtocolError("broken Lua key in coast story")
                index += 1
                rows.append((key, parse_value()))
                keyed = True
            else:
                start = index
                value = parse_value()
                skip()
                if source[index] == "=" and isinstance(value, str):
                    index += 1
                    rows.append((value, parse_value()))
                    keyed = True
                else:
                    rows.append(value)
            skip()
            if source[index] == ",":
                index += 1
        if keyed:
            return {key: value for key, value in rows}
        return rows

    return parse_value()


def coast_tables():
    path = _root() / "Source/game/coastStory.lua"
    if not path.is_file():
        raise ProtocolError("missing Source/game/coastStory.lua")
    text = path.read_text()
    holes = _parse_lua_table(_lua_extract(text, "HOLES"))
    visibility = _parse_lua_table(_lua_extract(text, "BOULDER_VISIBILITY"))
    exit_cells = _parse_lua_table(_lua_extract(text, "B4_EXIT"))
    return {
        "holes": holes,
        "visibility": visibility,
        "b4_exit": [(cell["x"], cell["y"]) for cell in exit_cells],
        "path": "Source/game/coastStory.lua",
    }


def story_victory():
    data = load_json("Source/data/endgame/story.json")
    road = data.get("victory_road")
    route = data.get("route23")
    if not isinstance(road, dict) or not road.get("switches") or not road.get("hole"):
        raise ProtocolError("missing victory_road switches in " + STORY_LINE)
    if not isinstance(route, dict) or not route.get("guards") or not route.get("reset_events"):
        raise ProtocolError("missing route23 guards in " + STORY_LINE)
    return road, route


def _visible(rules, flags):
    if not rules:
        return True
    for rule in rules:
        if (flags.get(rule["id"]) is True) != rule["equals"]:
            return False
    return True


def _holes_for(tables, map_name):
    key = map_name if str(map_name).startswith("pokered:") else "pokered:" + str(map_name)
    floor = tables["holes"].get(key)
    if not floor or not floor.get("falls"):
        return []
    coords = floor["coords"]
    falls = floor["falls"]
    if len(coords) != len(falls):
        raise ProtocolError(map_name + " hole list does not match its flags (" + COAST_LINE + ")")
    return [
        {"x": coord["x"], "y": coord["y"], "flag": fall["flag"], "index": index}
        for index, (coord, fall) in enumerate(zip(coords, falls), 1)
    ]


def _walk_region(data, start, blocked, holes):
    if start in blocked or start in holes:
        return set()
    x, y = start
    if not (0 <= x < data.width and 0 <= y < data.height) or data.blocked_cell(x, y):
        return set()
    seen = {start}
    queue = deque([start])
    while queue:
        cx, cy = queue.popleft()
        for dx, dy in DIRS.values():
            nx, ny = cx + dx, cy + dy
            step = (nx, ny)
            if step in seen or step in blocked or step in holes:
                continue
            if not (0 <= nx < data.width and 0 <= ny < data.height) or data.blocked_cell(nx, ny):
                continue
            seen.add(step)
            queue.append(step)
    return seen


def solve_holes(data, start, actors, holes, static):
    """Player-aware pushes. A boulder that lands on a hole is removed and sets that hole's flag."""
    if not holes:
        raise ProtocolError(data.name + " has no boulder holes (" + COAST_LINE + ")")
    if not actors:
        raise ProtocolError(data.name + " has no pushable boulder (" + BOULDER_LINE + ")")
    hole_at = {(hole["x"], hole["y"]): hole for hole in holes}
    needed = {hole["flag"] for hole in holes}
    initial = tuple(sorted((actor["id"], actor["x"], actor["y"]) for actor in actors))
    queue = deque([(initial, frozenset(), start, [])])
    seen = set()
    states = 0
    while queue:
        boxes, filled, player, path = queue.popleft()
        occupied = set(static)
        occupied.update((x, y) for _ident, x, y in boxes)
        region = _walk_region(data, player, occupied, set(hole_at))
        if not region:
            continue
        key = (boxes, filled, min(region))
        if key in seen:
            continue
        seen.add(key)
        states += 1
        if states > 250000:
            raise ProtocolError(
                data.name + " boulder search did not finish; the hole state is unsolved ("
                + COAST_LINE + ")"
            )
        if needed <= filled:
            return path, player, states
        for bid, bx, by in boxes:
            for direction, (dx, dy) in DIRS.items():
                behind = (bx - dx, by - dy)
                dest = (bx + dx, by + dy)
                if behind not in region or dest in occupied:
                    continue
                tx, ty = dest
                if not (0 <= tx < data.width and 0 <= ty < data.height):
                    continue
                landing = hole_at.get(dest)
                if landing is not None and landing["flag"] in filled:
                    continue
                if landing is None and data.blocked_cell(tx, ty):
                    continue
                kept = []
                for oid, ox, oy in boxes:
                    if oid != bid:
                        kept.append((oid, ox, oy))
                    elif landing is None:
                        kept.append((oid, tx, ty))
                step = {
                    "kind": "push",
                    "direction": direction,
                    "boulder": bid,
                    "from": (bx, by),
                    "to": dest,
                    "player": list(behind),
                    "hole_flag": None if landing is None else landing["flag"],
                }
                nxt_filled = filled if landing is None else filled | {landing["flag"]}
                queue.append((tuple(sorted(kept)), nxt_filled, (bx, by), path + [step]))
    raise ProtocolError(
        data.name + " boulder state cannot reach the holes from "
        + str(start) + " (" + COAST_LINE + ", " + PUSH_LINE + ")"
    )


def solve_switch(data, start, boulder, goal, static, opened):
    """One boulder, two bumps per push. opened cells count as open ground."""
    queue = deque([(boulder, start, [])])
    seen = set()
    states = 0
    while queue:
        box, player, path = queue.popleft()
        blocked = set(static)
        blocked.add(box)
        # The gate stays solid until this boulder is standing on the switch.
        region = _walk_open(data, player, blocked, opened if box == goal else ())
        if not region:
            continue
        key = (box, min(region))
        if key in seen:
            continue
        seen.add(key)
        states += 1
        if states > 250000:
            break
        if box == goal:
            return path, player, states
        for direction, (dx, dy) in DIRS.items():
            behind = (box[0] - dx, box[1] - dy)
            dest = (box[0] + dx, box[1] + dy)
            if behind not in region or dest in static:
                continue
            tx, ty = dest
            if not (0 <= tx < data.width and 0 <= ty < data.height):
                continue
            if data.blocked_cell(tx, ty):
                continue
            step = {
                "kind": "push",
                "direction": direction,
                "from": box,
                "to": dest,
                "player": behind,
            }
            queue.append((dest, box, path + [step]))
    return None, None, states


def _walk_open(data, start, blocked, extra_open):
    extra = set(extra_open)
    if start in blocked:
        return set()
    x, y = start
    if not (0 <= x < data.width and 0 <= y < data.height):
        return set()
    if data.blocked_cell(x, y) and start not in extra:
        return set()
    seen = {start}
    queue = deque([start])
    while queue:
        cx, cy = queue.popleft()
        for dx, dy in DIRS.values():
            nx, ny = cx + dx, cy + dy
            step = (nx, ny)
            if step in seen or step in blocked:
                continue
            if not (0 <= nx < data.width and 0 <= ny < data.height):
                continue
            if data.blocked_cell(nx, ny) and step not in extra:
                continue
            seen.add(step)
            queue.append(step)
    return seen


def walk_cells(data, start, goal, blocked, extra_open=()):
    region_parent = {start: None}
    if start in blocked:
        return None
    queue = deque([start])
    extra = set(extra_open)
    while queue:
        cell = queue.popleft()
        if cell == goal:
            path = []
            cursor = cell
            while region_parent[cursor] is not None:
                previous, direction = region_parent[cursor]
                path.append({"kind": "walk", "direction": direction, "to": cursor, "from": previous})
                cursor = previous
            path.reverse()
            return path
        x, y = cell
        for direction, (dx, dy) in DIRS.items():
            nxt = (x + dx, y + dy)
            if nxt in region_parent or nxt in blocked:
                continue
            nx, ny = nxt
            if not (0 <= nx < data.width and 0 <= ny < data.height):
                continue
            if data.blocked_cell(nx, ny) and nxt not in extra:
                continue
            region_parent[nxt] = (cell, direction)
            queue.append(nxt)
    return None


def block_cells(block, padding=0):
    cells = []
    for dy in (0, 1):
        for dx in (0, 1):
            cells.append((block["x"] * 2 + dx + padding, block["y"] * 2 + dy))
    return cells


def late_handoff(prior):
    """None leaves the early route alone. A late name resumes. The last early phase starts Surf."""
    if not isinstance(prior, dict):
        return None
    from tools.harness.brock_journey import LEGACY_SEGMENTS, PHASE_NAMES
    name = LEGACY_SEGMENTS.get(prior.get("segment"), prior.get("segment"))
    complete = prior.get("segment_complete") is True
    phases = active_late_phases()
    if name in phases:
        index = phases.index(name)
        if not complete:
            return name
        if index + 1 < len(phases):
            return phases[index + 1]
        return "complete"
    if name == PHASE_NAMES[-1] and complete:
        return phases[0]
    return None


_INSTALLED = False


def install():
    """Accept late segments and continue them after the published route. Idempotent."""
    global _INSTALLED
    if _INSTALLED:
        return
    from tools.harness import restarting
    from tools.harness.brock_journey import PHASE_NAMES, BrockJourney
    original_names = restarting._brock_phase_names
    original_continue = BrockJourney.continue_saved

    def names():
        return set(original_names()).union(active_late_phases())

    def continue_saved(self, prior):
        if self.config.get("segment") != "brock":
            return original_continue(self, prior)
        handoff = late_handoff(prior)
        if handoff is None:
            return original_continue(self, prior)
        boot = prior
        segment = prior.get("segment") if isinstance(prior, dict) else None
        if segment not in PHASE_NAMES:
            boot = dict(prior)
            boot["segment"] = PHASE_NAMES[-1]
            boot["segment_complete"] = True
        original_continue(self, boot)
        if handoff == "complete":
            last = active_late_phases()[-1]
            self._stored_segment = last
            self._stored_complete = True
            self.summary.update(
                route_complete=True, segment=last, segment_complete=True,
                acceptance="late sea route finished at the Indigo Plateau lobby",
            )
            self.write_receipt()
            return
        _run_late(self, handoff)

    restarting._brock_phase_names = names
    BrockJourney.continue_saved = continue_saved
    _INSTALLED = True


def _run_late(journey, name):
    phase = phase_object(name)
    phase.play(journey)
    finished = name == active_late_phases()[-1]
    journey._finish_slice(name, finished)


def phase_object(name):
    _require_phase(name)
    from tools.harness.route21_journey import ROUTE21_PHASE
    from tools.harness.seafoam_journey import SEAFOAM_PHASE
    from tools.harness.surf_journey import CINNABAR_PHASE, SURF_PHASE
    from tools.harness.victory_road_journey import VICTORY_PHASE
    return {
        "surf-route19": SURF_PHASE,
        "seafoam-strength": SEAFOAM_PHASE,
        "route20-cinnabar": CINNABAR_PHASE,
        "route21-cinnabar": ROUTE21_PHASE,
        "victory-road": VICTORY_PHASE,
    }[name]


def _advance_field_travel(journey, move, destination=None):
    """Brock drain does not own the fieldTravel root. Finish Surf or Fly here."""
    for _ in range(40):
        if journey.state.get("root") != "fieldTravel":
            return
        observed = journey.observe("midgame-state")
        runtime = observed.get("fieldRuntime") or {}
        if runtime.get("installed") is not True:
            raise ProtocolError("field travel controller is not integrated: " + move)
        phase = runtime.get("phase")
        if phase == "destination":
            if not destination:
                raise ProtocolError("Fly destination is missing (Source/data/fieldTravel.json)")
            visited = (observed.get("fieldTravel") or {}).get("visited") or []
            if destination not in visited:
                raise ProtocolError(
                    "Fly destination was never visited: " + destination
                    + " (Source/domain/fieldTravel.lua:95)"
                )
            picked = False
            for _step in range(12):
                if runtime.get("selected") == destination:
                    journey.send("press a")
                    picked = True
                    break
                journey.send("press down")
                runtime = journey.observe("midgame-state").get("fieldRuntime") or {}
            if not picked:
                raise ProtocolError("visited Fly destination missing from actual picker: " + destination)
        elif phase == "confirm":
            menu = (observed.get("fieldUI") or {}).get("menu") or {}
            if menu.get("options") != ["NO", "YES"]:
                raise ProtocolError("actual field travel confirmation differs")
            if menu.get("selected") != 2:
                journey.send("press down")
            journey.send("press a")
        elif phase == "announce":
            journey.send("press a")
        elif phase in {"moving", "push", "fade"}:
            journey.send("wait 3")
        elif phase == "result":
            raise ProtocolError("actual field travel failed: " + str(runtime.get("last")))
        else:
            raise ProtocolError("unavailable field travel phase: " + str(phase))
    raise ProtocolError("field travel did not return to the overworld: " + move)


def use_field(journey, index, move, direction=None, destination=None):
    """Party menu field action. A direction faces first; Surf then steps onto water."""
    from tools.harness.journeys import lookup
    from tools.harness.parcel_journey import sequence
    runtime = journey.observe("midgame-state").get("fieldRuntime") or {}
    if not runtime.get("installed"):
        raise ProtocolError("field travel controller is not integrated: " + move)
    if direction:
        # Facing into water or a boulder does not move. Surf's own action takes the step.
        journey.face(direction)
    journey.send("press b")
    journey.pause_option("POKEMON")
    journey.send("press a")
    journey.require(root="party")
    journey.select("party_ui.selected", index)
    journey.send("press a")
    options = sequence(lookup(journey.state, "party_ui.menu.options"), "field options")
    if options.count(move.upper()) != 1:
        raise ProtocolError("unavailable actual party field action: " + move)
    journey.select("party_ui.menu.selected", options.index(move.upper()) + 1)
    journey.send("press a")
    journey.require(root="fieldTravel")
    _advance_field_travel(journey, move, destination)
    journey.drain()
    result = journey.observe("midgame-state").get("fieldRuntime", {}).get("last")
    if not isinstance(result, dict) or result.get("key") != move or result.get("kind") != "complete":
        raise ProtocolError("actual field travel did not complete: " + move)


def drive(journey, commands):
    """press/wait strings, a field-use dict, or a boulder push. face() is the first bump."""
    for command in commands:
        if isinstance(command, str):
            journey.send(command)
            continue
        if not isinstance(command, dict):
            raise ProtocolError("unknown late-sea command")
        op = command.get("op")
        if op == "field":
            use_field(
                journey, command["party_index"], command["move"],
                command.get("direction"), command.get("destination"),
            )
        elif op == "push":
            journey.face(command["direction"])
            journey.send("press " + command["direction"], "wait 8")
        else:
            raise ProtocolError("unknown late-sea command: " + str(op))


def gaps():
    """Source differences the phases do not paper over. fails_phase is the cinnabar route only."""
    return [
        {
            "id": "route20-west-sea",
            "fails_phase": True,
            "phase": "route20-cinnabar",
            "source": "Source/data/zCoast/Route20.json",
            "also": CONNECTION_LINE,
            "pokered": "maps/Route20.blk and scripts/Route20.asm",
            "impact": (
                "The west-sea surf component, including the x=0 edge that sourceMaps.connection "
                "sends to Cinnabar, does not touch the east sea reached from Route 19 or the island "
                "land that holds the Seafoam doors. Route 20 to Cinnabar has no walk or surf path."
            ),
        },
        {
            "id": "victory-road-2f-boulder-toggle",
            "fails_phase": False,
            "phase": "victory-road",
            "source": VISIBILITY_LINE,
            "also": "Source/game/endgameStory.lua:1142",
            "pokered": "data/maps/toggleable_objects.asm VictoryRoad2F boulder 3; scripts/VictoryRoad3F.asm hole ShowObject; scripts/Route23.asm HideObject",
            "impact": (
                "Pokered hides Victory Road 2F boulder 3 until the 3F hole shows it. "
                "Source leaves pokered:VICTORY_ROAD_2F:objects:13 visible and does not read "
                "TOGGLE_VICTORY_ROAD_2F_BOULDER for that object. The exit used here does not "
                "need that boulder or EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH2."
            ),
        },
    ]
