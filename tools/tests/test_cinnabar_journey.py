"""Host checks for the Pokémon Mansion and Cinnabar Gym journey plans.

Door bytes, hole landings, and quiz answers are parsed from the pinned pokered
tree. Collision comes from the maps the game ships. The plan module is not the parser.
"""

import json
import re
import tempfile
import unittest
from pathlib import Path

from tools.harness import cinnabar_journey
from tools.harness.protocol import ProtocolError
from tools.tests._env import pokered_reference

ROOT = Path(__file__).resolve().parents[2]
POKERED = None
MANSION = ("POKEMON_MANSION_1F", "POKEMON_MANSION_2F", "POKEMON_MANSION_3F", "POKEMON_MANSION_B1F")
FILES = {
    "POKEMON_MANSION_1F": "PokemonMansion1F",
    "POKEMON_MANSION_2F": "PokemonMansion2F",
    "POKEMON_MANSION_3F": "PokemonMansion3F",
    "POKEMON_MANSION_B1F": "PokemonMansionB1F",
    "CINNABAR_GYM": "CinnabarGym",
    "CINNABAR_ISLAND": "CinnabarIsland",
}
GATE_CELLS = {0x2D: {(0, 1), (1, 1)}, 0x5F: {(1, 0), (1, 1)}, 0x54: {(0, 0), (1, 0)}}
OPEN_FLOOR = 0x0E


def read_asm(relative):
    global POKERED
    if POKERED is None:
        POKERED = pokered_reference()
    return (POKERED / relative).read_text(encoding="utf-8")


def shipped_json(name):
    return json.loads((ROOT / "Source/data/zCoast" / (name + ".json")).read_text(encoding="utf-8"))


def item_id(symbol):
    text = (ROOT / "Source/data/items.lua").read_text(encoding="utf-8")
    needle = '["' + symbol + '"] = "'
    return text.split(needle, 1)[1].split('"', 1)[0]


def quadrant_blocked(block, x, y):
    pattern = GATE_CELLS.get(block)
    if pattern is None:
        return block != OPEN_FLOOR
    return (x % 2, y % 2) in pattern


def event_consts():
    value = None
    names = {}
    for raw in read_asm("constants/event_constants.asm").splitlines():
        line = raw.split(";", 1)[0].strip()
        if line == "const_def" or line.startswith("const_def "):
            value = 0
            continue
        nxt = re.match(r"const_next\s+\$([0-9A-Fa-f]+)", line)
        if nxt:
            value = int(nxt.group(1), 16)
            continue
        skip = re.match(r"const_skip\s+(\d+)", line)
        if skip and value is not None:
            value += int(skip.group(1))
            continue
        named = re.match(r"const\s+([A-Za-z0-9_]+)", line)
        if named and value is not None:
            names[named.group(1)] = value
            value += 1
    return names


def flag_at(names, base, bit):
    target = (names[base] & ~7) + bit
    found = [name for name, value in names.items() if value == target]
    if len(found) != 1:
        raise AssertionError((base, bit, target, found))
    return found[0]


def helper_bytes(text):
    found = {}
    for name, byte in re.findall(r"^(\w+):\n\tld a, \$([0-9A-Fa-f]+)", text, re.M):
        found[name] = int(byte, 16)
    return found


def door_writes(body, helpers):
    pending_byte = None
    pending = None
    found = []
    for raw in body.splitlines():
        line = raw.split(";", 1)[0]
        loaded = re.search(r"ld a, \$([0-9A-Fa-f]+)", line)
        if loaded:
            pending_byte = int(loaded.group(1), 16)
            continue
        block = re.search(r"lb bc,\s*(\d+),\s*(\d+)", line)
        if block:
            pending = (int(block.group(2)), int(block.group(1)))
            continue
        call = re.search(r"(?:call|jp) (\w+)", line)
        if call and pending is not None:
            target = call.group(1)
            byte = helpers[target] if target in helpers else pending_byte
            if byte is None:
                raise AssertionError(line)
            found.append({"x": pending[0], "y": pending[1], "block": byte})
            pending = None
            pending_byte = None
    return found


def mansion_doors(constant):
    text = read_asm("scripts/" + FILES[constant] + ".asm")
    body = text.split("CheckReplaceSwitchDoorBlocks:", 1)[1]
    lines = []
    for line in body.splitlines()[1:]:
        if re.match(r"^[A-Za-z_]\w*:", line):
            break
        lines.append(line)
    label = next(
        (index for index, line in enumerate(lines) if re.match(r"^\.switchTurnedOn:?\s*$", line)),
        None,
    )
    if label is None:
        raise AssertionError(constant + " switch label")
    helpers = helper_bytes(text)
    closed = {(row["x"], row["y"]): row["block"] for row in door_writes("\n".join(lines[:label]), helpers)}
    opened = {(row["x"], row["y"]): row["block"] for row in door_writes("\n".join(lines[label + 1:]), helpers)}
    if set(closed) != set(opened) or not closed:
        raise AssertionError(constant)
    return [{"x": x, "y": y, "off": closed[(x, y)], "on": opened[(x, y)]} for x, y in sorted(closed)]


def mansion_switches():
    text = read_asm("data/events/hidden_events.asm")
    found = {}
    parts = re.split(r"hidden_events_for (POKEMON_MANSION_\w+)", text)
    for index in range(1, len(parts), 2):
        body = parts[index + 1].split("hidden_events_for", 1)[0]
        coords = [(int(x), int(y)) for x, y in re.findall(
            r"hidden_event\s+(\d+),\s*(\d+),\s*Mansion\w*Script_Switches", body)]
        if coords:
            found["pokered:" + parts[index]] = coords
    return found


def mansion_holes():
    listing = read_asm("data/maps/special_warps.asm").split("DungeonWarpList:", 1)[1].split("db -1", 1)[0]
    rows = re.findall(r"db (POKEMON_MANSION_\w+),\s*(\d+)", listing)
    data = read_asm("data/maps/special_warps.asm").split("DungeonWarpData:", 1)[1]
    data = data.split("MACRO special_warp_spec", 1)[0]
    landings = re.findall(r"fly_warp (POKEMON_MANSION_\w+),\s*(\d+),\s*(\d+)", data)
    script = read_asm("scripts/PokemonMansion3F.asm")
    coords = [(int(x), int(y)) for x, y in re.findall(
        r"dbmapcoord\s+(\d+),\s*(\d+)", script.split(".holeCoords:", 1)[1].split("db -1", 1)[0])]
    if not (len(rows) == len(landings) == len(coords) == 3):
        raise AssertionError((rows, landings, coords))
    holes = {}
    for index, ((x, y), (map_name, warp_id), (_fly_map, lx, ly)) in enumerate(zip(coords, rows, landings), start=1):
        if int(warp_id) != index or map_name != _fly_map:
            raise AssertionError((index, map_name, warp_id, _fly_map))
        holes[("pokered:POKEMON_MANSION_3F", x, y)] = {
            "map": FILES[map_name], "x": int(lx), "y": int(ly), "constant": map_name,
        }
    return holes


def object_rows(constant):
    text = read_asm("data/maps/objects/" + FILES[constant] + ".asm")
    body = text.split("def_object_events", 1)[1].split("def_warps_to", 1)[0]
    rows = []
    for index, match in enumerate(re.finditer(
            r"object_event\s+(\d+),\s*(\d+),\s+(\w+),\s+\w+,\s+(UP|DOWN|LEFT|RIGHT|NONE)(.*)",
            body), start=1):
        rows.append({
            "index": index, "x": int(match.group(1)), "y": int(match.group(2)),
            "sprite": match.group(3), "facing": match.group(4), "tail": match.group(5),
            "id": "pokered:{}:objects:{}".format(constant, index),
        })
    return rows


def warps_of(constant):
    text = read_asm("data/maps/objects/" + FILES[constant] + ".asm")
    body = text.split("def_warp_events", 1)[1].split("def_", 1)[0]
    return [{"index": index, "x": int(x), "y": int(y), "dest": dest, "dest_warp": int(warp)}
            for index, (x, y, dest, warp) in enumerate(
                re.findall(r"warp_event\s+(\d+),\s*(\d+),\s+(\w+),\s*(\d+)", body), start=1)]


def quizzes():
    text = read_asm("data/events/hidden_events.asm")
    body = text.split("hidden_events_for CINNABAR_GYM", 1)[1].split("db -1", 1)[0]
    rows = []
    for x, y, answer, index in re.findall(
            r"hidden_event\s+(\d+),\s*(\d+),\s*PrintCinnabarQuiz,\s*\((TRUE|FALSE)\s*<<\s*4\)\s*\|\s*(\d+)",
            body):
        rows.append({"x": int(x), "y": int(y), "index": int(index),
                     "answer": "no" if answer == "TRUE" else "yes"})
    return rows


def gates():
    text = read_asm("engine/events/hidden_events/cinnabar_gym_quiz.asm")
    horizontal = int(re.search(r"HORIZONTAL_GATE_BLOCK\s+EQU \$([0-9A-Fa-f]+)", text).group(1), 16)
    vertical = int(re.search(r"VERTICAL_GATE_BLOCK\s+EQU \$([0-9A-Fa-f]+)", text).group(1), 16)
    names = {"HORIZONTAL_GATE_BLOCK": horizontal, "VERTICAL_GATE_BLOCK": vertical}
    body = text.split("CinnabarGymGateCoords:", 1)[1]
    rows = []
    for index, (x, y, block) in enumerate(
            re.findall(r"gym_gate_coord\s+(\d+),\s*(\d+),\s+(\w+)", body), start=1):
        rows.append({"index": index, "x": int(x), "y": int(y), "closed": names[block], "open": 0x0E})
    match = re.search(r"^\.unlocked\s+ld a, \$([0-9A-Fa-f]+)", text, re.M)
    if match is None or int(match.group(1), 16) != 0x0E:
        raise AssertionError("open floor byte")
    return rows


def observe(zone, x, y, flags=None, slots=None):
    return {
        "zone_id": zone,
        "player": {"x": x, "y": y},
        "session": {"flags": {"quest": flags or {}}, "inventory": {"slots": slots or []}},
    }


class CinnabarJourneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = cinnabar_journey.load(ROOT)
        cls.doors = {constant: mansion_doors(constant) for constant in MANSION}
        cls.switches = mansion_switches()
        cls.holes = mansion_holes()
        cls.collision = {FILES[constant]: shipped_json(FILES[constant])["collision"] for constant in MANSION}
        cls.collision["CinnabarGym"] = shipped_json("CinnabarGym")["collision"]
        cls.objects = {FILES[constant]: {(row["x"], row["y"]) for row in object_rows(constant)}
                       for constant in list(MANSION) + ["CINNABAR_GYM"]}
        cls.warps = {constant: warps_of(constant) for constant in list(MANSION) + ["CINNABAR_GYM", "CINNABAR_ISLAND"]}

    def _blocked(self, file_name, x, y, switch_on):
        if (x, y) in self.objects[file_name]:
            return True
        constant = next(key for key, name in FILES.items() if name == file_name)
        for door in self.doors[constant]:
            if door["x"] == x // 2 and door["y"] == y // 2:
                return quadrant_blocked(door["on"] if switch_on else door["off"], x, y)
        grid = self.collision[file_name]
        if y < 0 or x < 0 or y >= len(grid) or x >= len(grid[0]):
            return True
        return grid[y][x] != 0

    def test_switches_flip_pokered_doors_in_both_states(self):
        self.assertEqual(set(self.switches), set(self.plan.switches))
        for zone, coords in self.switches.items():
            self.assertEqual(sorted(self.plan.switches[zone]), sorted(coords))
            for x, y in coords:
                self.assertEqual(self.plan.door_block(zone, x, y, False), None)
        for constant, doors in self.doors.items():
            zone = "pokered:" + constant
            published = {(door["x"], door["y"]): door for door in self.plan.mansion[zone]["doors"]}
            self.assertEqual(set(published), {(door["x"], door["y"]) for door in doors})
            for door in doors:
                self.assertEqual(self.plan.door_block(zone, door["x"], door["y"], False), door["off"])
                self.assertEqual(self.plan.door_block(zone, door["x"], door["y"], True), door["on"])
                self.assertEqual(published[(door["x"], door["y"])]["off"], door["off"])
                self.assertEqual(published[(door["x"], door["y"])]["on"], door["on"])
                self.assertNotEqual(door["off"], door["on"])

    def test_route_reaches_secret_key_under_switch_states(self):
        published_holes = {key: {"map": row["map"], "x": row["x"], "y": row["y"]} for key, row in self.holes.items()}
        self.assertEqual(self.plan.holes, published_holes)
        secret = next(row for row in object_rows("POKEMON_MANSION_B1F") if "SECRET_KEY" in row["tail"])
        self.assertEqual(secret["id"], self.plan.secret_key["id"])
        self.assertEqual((secret["x"], secret["y"]), (self.plan.secret_key["x"], self.plan.secret_key["y"]))
        self.assertEqual(self.plan.secret_key["item"], item_id("SECRET_KEY"))
        self.assertEqual(self.plan.secret_key["source_item"], "SECRET_KEY")
        island = read_asm("scripts/CinnabarIsland.asm")
        self.assertIn("ResetEvent EVENT_MANSION_SWITCH_ON", island)
        steps = self.plan.steps
        self.assertEqual(steps[0]["kind"], "start")
        self.assertFalse(steps[0]["switch_on"])
        arrival = next(warp for warp in self.warps["CINNABAR_ISLAND"] if warp["dest"] == "POKEMON_MANSION_1F")
        entrance = self.warps["POKEMON_MANSION_1F"][arrival["dest_warp"] - 1]
        self.assertEqual((steps[0]["map"], steps[0]["x"], steps[0]["y"]),
                         (FILES["POKEMON_MANSION_1F"], entrance["x"], entrance["y"]))
        previous = steps[0]
        for step in steps[1:]:
            if step["kind"] == "walk":
                self.assertEqual(step["map"], previous["map"])
                self.assertEqual(abs(step["x"] - previous["x"]) + abs(step["y"] - previous["y"]), 1)
                self.assertEqual(step["switch_on"], previous["switch_on"])
                self.assertNotIn(("pokered:POKEMON_MANSION_3F", step["x"], step["y"]), self.holes)
                self.assertFalse(self._blocked(step["map"], step["x"], step["y"], step["switch_on"]))
            elif step["kind"] == "switch":
                self.assertEqual((step["map"], step["x"], step["y"]), (previous["map"], previous["x"], previous["y"]))
                self.assertEqual(step["switch_on"], (not previous["switch_on"]))
                zone = "pokered:" + next(key for key, name in FILES.items() if name == step["map"])
                self.assertIn((step["statue_x"], step["statue_y"]), self.switches[zone])
                self.assertEqual((step["x"], step["y"]), (step["statue_x"], step["statue_y"] + 1))
            elif step["kind"] == "warp":
                self.assertEqual(step["from_map"], previous["map"])
                self.assertEqual(abs(step["from_x"] - previous["x"]) + abs(step["from_y"] - previous["y"]), 1)
                self.assertEqual(step["switch_on"], previous["switch_on"])
                source = next(key for key, name in FILES.items() if name == step["from_map"])
                warp = next(row for row in self.warps[source] if (row["x"], row["y"]) == (step["from_x"], step["from_y"]))
                self.assertNotEqual(warp["dest"], "LAST_MAP")
                dest = self.warps[warp["dest"]][warp["dest_warp"] - 1]
                self.assertEqual((step["map"], step["x"], step["y"]), (FILES[warp["dest"]], dest["x"], dest["y"]))
            elif step["kind"] == "fall":
                self.assertEqual(step["from_map"], "PokemonMansion3F")
                hole = self.holes[("pokered:POKEMON_MANSION_3F", step["from_x"], step["from_y"])]
                self.assertEqual((step["map"], step["x"], step["y"]), (hole["map"], hole["x"], hole["y"]))
                self.assertEqual(step["switch_on"], previous["switch_on"])
                self.assertFalse(self._blocked(step["map"], step["x"], step["y"], step["switch_on"]))
            else:
                self.fail(step["kind"])
            previous = step
        end = steps[-1]
        self.assertEqual(end["map"], "PokemonMansionB1F")
        self.assertEqual(abs(end["x"] - secret["x"]) + abs(end["y"] - secret["y"]), 1)
        self.assertFalse(self._blocked(end["map"], end["x"], end["y"], end["switch_on"]))
        self.assertTrue(self.plan.reaches_adjacent("PokemonMansionB1F", secret["x"], secret["y"]))

    def test_quiz_answers_and_wrong_answer_match_pokered(self):
        parsed = quizzes()
        self.assertEqual([row["index"] for row in parsed], [1, 2, 3, 4, 5, 6])
        published = {row["index"]: row for row in self.plan.quizzes}
        self.assertEqual(set(published), {row["index"] for row in parsed})
        names = event_consts()
        self.assertEqual(names["EVENT_BEAT_CINNABAR_GYM_TRAINER_0"] % 8, 2)
        self.assertEqual(names["EVENT_CINNABAR_GYM_GATE0_UNLOCKED"] % 8, 0)
        quiz_asm = read_asm("engine/events/hidden_events/cinnabar_gym_quiz.asm")
        wrong = quiz_asm.split(".wrongAnswer", 1)[1].split("CinnabarGymQuizCorrectText:", 1)[0]
        self.assertIn("add $2", wrong)
        self.assertLess(wrong.index("ret nz"), wrong.index("[wOpponentAfterWrongAnswer]"))
        gym_asm = read_asm("scripts/CinnabarGym.asm")
        opened = gym_asm.split("CinnabarGymOpenGateScript:", 1)[1].split("CinnabarGymBlainePostBattleScript:", 1)[0]
        self.assertLess(opened.index("LOST_BATTLE"), opened.index("FLAG_SET"))
        for row in parsed:
            got = published[row["index"]]
            self.assertEqual((got["x"], got["y"], got["answer"]), (row["x"], row["y"], row["answer"]))
            correct = self.plan.answer(row["index"], row["answer"])
            gate = flag_at(names, "EVENT_CINNABAR_GYM_GATE0_UNLOCKED", row["index"])
            trainer = flag_at(names, "EVENT_BEAT_CINNABAR_GYM_TRAINER_0", row["index"] + 2)
            self.assertTrue(correct["correct"])
            self.assertFalse(correct["battle"])
            self.assertEqual(correct["flag"], gate)
            other = "yes" if row["answer"] == "no" else "no"
            missed = self.plan.answer(row["index"], other)
            self.assertFalse(missed["correct"])
            self.assertTrue(missed["battle"])
            self.assertEqual(missed["opponent"], row["index"] + 2)
            self.assertEqual(missed["win_sets"], [trainer, gate])
            self.assertEqual(missed["loss_sets"], [])
            beaten = self.plan.answer(row["index"], other, beaten=True)
            self.assertTrue(beaten["battle"])
            self.assertTrue(beaten["shipped_ignores_beaten_flag"])
        parsed_gates = gates()
        self.assertEqual(parsed_gates, [
            {"index": row["index"], "x": row["x"], "y": row["y"], "closed": row["closed"], "open": row["open"]}
            for row in self.plan.gates])

    def test_secret_key_opens_the_gym_and_blaine_is_placed(self):
        island = next(warp for warp in self.warps["CINNABAR_ISLAND"] if warp["dest"] == "CINNABAR_GYM")
        self.assertEqual((island["x"], island["y"], island["dest_warp"]), (18, 3, 1))
        script = read_asm("scripts/CinnabarIsland.asm")
        door = script.split("CinnabarIslandDefaultScript:", 1)[1].split("CinnabarIslandPlayerMovingScript:", 1)[0]
        self.assertIn("SECRET_KEY", door)
        self.assertIn("cp 4", door)
        self.assertIn("cp 18", door)
        self.assertEqual((self.plan.gym_door["warp_x"], self.plan.gym_door["warp_y"]), (18, 3))
        self.assertEqual((self.plan.gym_door["lock_x"], self.plan.gym_door["lock_y"]), (18, 4))
        blaine = next(row for row in object_rows("CINNABAR_GYM") if "BLAINE" in row["tail"] or row["sprite"] == "SPRITE_MIDDLE_AGED_MAN")
        self.assertEqual((blaine["x"], blaine["y"]), (self.plan.blaine["x"], self.plan.blaine["y"]))
        self.assertEqual(self.plan.blaine["id"], blaine["id"])
        self.assertEqual(self.plan.blaine["source_item"], "TM_FIRE_BLAST")
        self.assertEqual(self.plan.blaine["item"], item_id("TM_FIRE_BLAST"))
        gym_script = read_asm("scripts/CinnabarGym.asm")
        self.assertIn("SetEvent EVENT_BEAT_BLAINE", gym_script)
        self.assertIn("TM_FIRE_BLAST", gym_script)
        self.assertIn("SetEvent EVENT_GOT_TM38", gym_script)
        self.assertIn("BIT_VOLCANOBADGE", gym_script)
        self.assertIn("EVENT_BEAT_BLAINE", self.plan.blaine["flags"])
        self.assertIn("BADGE_VOLCANO", self.plan.blaine["flags"])
        self.assertIn("EVENT_GOT_TM38", self.plan.blaine["flags"])
        key = item_id("SECRET_KEY")
        inside = observe("pokered:CINNABAR_GYM", 16, 17, {}, [])
        with self.assertRaises(ProtocolError) as denied:
            self.plan.require_state(inside)
        self.assertIn("game state differs", str(denied.exception))
        on_warp = observe(self.plan.gym_door["zone"], 18, 3, {}, [])
        with self.assertRaises(ProtocolError):
            self.plan.require_state(on_warp)
        locked_tile = observe(self.plan.gym_door["zone"], 18, 4, {}, [])
        self.plan.require_state(locked_tile)
        held = [{"id": key, "quantity": 1}]
        self.plan.require_state(observe("pokered:CINNABAR_GYM", 16, 17, {}, held))
        reward = observe("pokered:CINNABAR_ISLAND", 1, 1, {"EVENT_GOT_TM38": True}, held)
        with self.assertRaises(ProtocolError):
            self.plan.require_state(reward)
        flag_only = observe("pokered:CINNABAR_ISLAND", 1, 1, {self.plan.secret_key["flag"]: True}, [])
        self.assertFalse(self.plan.complete(flag_only, "mansion"))
        self.assertIn(key, self.plan.pending(flag_only, "mansion"))
        self.assertTrue(self.plan.complete(observe("pokered:CINNABAR_ISLAND", 1, 1, {}, held), "mansion"))
        steps = self.plan.gym_steps
        self.assertEqual((steps[0]["x"], steps[0]["y"]), (16, 17))
        quiz_rows = {row["index"]: row for row in quizzes()}
        gate_rows = {row["index"]: row for row in gates()}
        objects = self.objects["CinnabarGym"]
        warps = {(warp["x"], warp["y"]) for warp in self.warps["CINNABAR_GYM"]}
        grid = self.collision["CinnabarGym"]
        previous = steps[0]
        for step in steps[1:]:
            self.assertEqual(step["map"], "CinnabarGym")
            if step["kind"] == "walk":
                self.assertEqual(abs(step["x"] - previous["x"]) + abs(step["y"] - previous["y"]), 1)
                self.assertEqual(step["gates"], previous["gates"])
            elif step["kind"] == "quiz":
                self.assertEqual((step["x"], step["y"]), (previous["x"], previous["y"]))
                row = quiz_rows[step["index"]]
                self.assertEqual((step["x"], step["y"]), (row["x"], row["y"] + 1))
                self.assertEqual(step["choice"], row["answer"])
                self.assertEqual(set(step["gates"]), set(previous["gates"]) | {step["index"]})
            else:
                self.fail(step["kind"])
            self.assertNotIn((step["x"], step["y"]), objects)
            self.assertNotIn((step["x"], step["y"]), warps)

            def blocked(x, y, open_gates):
                if (x, y) in objects or (x, y) in warps:
                    return True
                for gate in gate_rows.values():
                    if gate["x"] == x // 2 and gate["y"] == y // 2:
                        block = gate["open"] if gate["index"] in open_gates else gate["closed"]
                        return quadrant_blocked(block, x, y)
                if y < 0 or x < 0 or y >= len(grid) or x >= len(grid[0]):
                    return True
                return grid[y][x] != 0

            self.assertFalse(blocked(step["x"], step["y"], set(step["gates"])))
            previous = step
        end = steps[-1]
        self.assertEqual(abs(end["x"] - blaine["x"]) + abs(end["y"] - blaine["y"]), 1)
        self.assertIn(self.plan.blaine["id"], {row["id"] for row in self.plan.gym_trainers})

    def test_missing_data_and_contradictory_state_fail(self):
        with tempfile.TemporaryDirectory(dir="/var/tmp") as temporary:
            with self.assertRaises(ProtocolError) as missing:
                cinnabar_journey.load(temporary)
        self.assertIn("missing data:", str(missing.exception))
        self.assertIn(temporary, str(missing.exception))
        with self.assertRaises(ProtocolError) as bad:
            self.plan.require_state([])
        self.assertIn("game state differs", str(bad.exception))
        with self.assertRaises(ProtocolError) as phase:
            self.plan.pending(observe("pokered:CINNABAR_ISLAND", 1, 1, {}, []), "missing")
        self.assertIn("missing data:", str(phase.exception))

        class Dummy:
            def _run_phase(self, name):
                return "original:" + name

        dummy = Dummy()
        dummy.state = observe("pokered:CINNABAR_ISLAND", 1, 1, {}, [])
        cinnabar_journey.install(Dummy)
        cinnabar_journey.install(Dummy)
        self.assertEqual(dummy._run_phase("erika"), "original:erika")
        with self.assertRaises(ProtocolError) as unfinished:
            dummy._run_phase("mansion")
        self.assertIn("mansion is not finished", str(unfinished.exception))
