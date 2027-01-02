"""Host checks for the Silph Co. and Sabrina journey plans.

Expectations come from the pinned pokered tree. Map collision and the item
ids come from the data the game ships. The plan module is not the parser.
"""

import json
import re
import tempfile
import unittest
from pathlib import Path

from tools.harness.protocol import ProtocolError
from tools.harness import silph_journey
from tools.tests._env import pokered_reference

ROOT = Path(__file__).resolve().parents[2]
POKERED = None
FACING = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
SILPH_FLOORS = ["SILPH_CO_{}F".format(floor) for floor in range(1, 12)]
PAD_MAPS = SILPH_FLOORS + ["SILPH_CO_ELEVATOR", "SAFFRON_GYM"]
ROUTE_DOORS = ("EVENT_SILPH_CO_3_UNLOCKED_DOOR2", "EVENT_SILPH_CO_11_UNLOCKED_DOOR")


def file_of(constant):
    if constant == "SILPH_CO_ELEVATOR":
        return "SilphCoElevator"
    if constant == "SAFFRON_GYM":
        return "SaffronGym"
    return "SilphCo" + constant.split("_")[-1]


def constant_of(file_name):
    if file_name == "SilphCoElevator":
        return "SILPH_CO_ELEVATOR"
    if file_name == "SaffronGym":
        return "SAFFRON_GYM"
    return "SILPH_CO_" + file_name[len("SilphCo"):]


def read_asm(relative):
    global POKERED
    if POKERED is None:
        POKERED = pokered_reference()
    return (POKERED / relative).read_text(encoding="utf-8")


def shipped_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def item_id(symbol):
    text = (ROOT / "Source/data/items.lua").read_text(encoding="utf-8")
    needle = '["' + symbol + '"] = "'
    return text.split(needle, 1)[1].split('"', 1)[0]


def warps_of(constant):
    text = read_asm("data/maps/objects/" + file_of(constant) + ".asm")
    body = text.split("def_warp_events", 1)[1].split("def_", 1)[0]
    rows = []
    for index, match in enumerate(
            re.finditer(r"warp_event\s+(\d+),\s*(\d+),\s+(\w+),\s*(\d+)", body), start=1):
        rows.append({
            "source_index": index, "x": int(match.group(1)), "y": int(match.group(2)),
            "dest_map": match.group(3), "dest_warp": int(match.group(4)),
        })
    return rows


def objects_of(constant):
    text = read_asm("data/maps/objects/" + file_of(constant) + ".asm")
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


def trainer_headers(constant):
    text = read_asm("scripts/" + file_of(constant) + ".asm")
    match = re.search(r"def_trainers(?:\s+(\d+))?", text)
    if match is None:
        return []
    start = int(match.group(1) or "1")
    chunk = text[match.end():].split("db -1", 1)[0]
    headers = []
    for index, row in enumerate(re.finditer(r"trainer\s+(EVENT_\w+),\s*(\d+)", chunk)):
        headers.append({"object_index": start + index, "flag": row.group(1), "sight": int(row.group(2))})
    return headers


def callback_doors(constant):
    text = read_asm("scripts/" + file_of(constant) + ".asm")
    marker = re.search(r"^(\w*GateCallback\w*):", text, re.M)
    if marker is None:
        return []
    lines = []
    for line in text[marker.end():].splitlines():
        if re.match(r"^[A-Za-z_]\w*:", line):
            break
        lines.append(line.split(";", 1)[0])
    flag = None
    byte = None
    doors = []
    for line in lines:
        event = re.search(r"CheckEvent(?:AfterBranchReuseA)?\s+(EVENT_SILPH_CO_\w+)", line)
        if event:
            flag = event.group(1)
            byte = None
            continue
        loaded = re.search(r"ld a, \$([0-9A-Fa-f]+)", line)
        if loaded and flag:
            byte = int(loaded.group(1), 16)
            continue
        block = re.search(r"lb bc,\s*(\d+),\s*(\d+)", line)
        if block and flag is not None and byte is not None:
            doors.append({
                "map": file_of(constant), "x": int(block.group(2)), "y": int(block.group(1)),
                "flag": flag, "closed": byte,
            })
            flag = None
            byte = None
    return doors


def open_blocks():
    text = read_asm("engine/events/card_key.asm")
    # The first cp SILPH_CO_11F only admits the 11F door tile. The open-block
    # choice is the later branch that stores wNewTileBlockID.
    match = re.search(
        r"cp SILPH_CO_11F\s+jr nz, \.notSilphCo11F\s+ld a, \$([0-9A-Fa-f]+)\s+"
        r"jr \.replaceCardKeyDoorTileBlock\s+\.notSilphCo11F\s+ld a, \$([0-9A-Fa-f]+)",
        text,
    )
    if match is None:
        raise AssertionError("card key open blocks")
    return {"SILPH_CO_11F": int(match.group(1), 16), "other": int(match.group(2), 16)}


def all_doors():
    opened = open_blocks()
    doors = []
    for constant in SILPH_FLOORS:
        for door in callback_doors(constant):
            door["open"] = opened["SILPH_CO_11F"] if constant == "SILPH_CO_11F" else opened["other"]
            door["constant"] = constant
            doors.append(door)
    return doors


def collision_of(file_name):
    data = shipped_json("Source/data/midgameSaffron/" + file_name + ".json")
    return data["collision"]


def solid(collision, x, y):
    if y < 0 or x < 0 or y >= len(collision) or x >= len(collision[0]):
        return True
    return collision[y][x] != 0


def sight_cells(collision, x, y, facing, span):
    if facing not in FACING or span <= 0:
        return []
    dx, dy = FACING[facing]
    cells = []
    for distance in range(1, span + 1):
        cell = (x + dx * distance, y + dy * distance)
        if solid(collision, *cell):
            break
        cells.append(cell)
    return cells


def door_cells(door):
    return {(door["x"] * 2 + dx, door["y"] * 2 + dy) for dx in (0, 1) for dy in (0, 1)}


def coord_list(text, label):
    body = text.split(label, 1)[1].split("db -1", 1)[0]
    return [(int(x), int(y)) for x, y in re.findall(r"dbmapcoord\s+(\d+),\s*(\d+)", body)]


def observe(zone, x, y, flags=None, slots=None):
    return {
        "zone_id": zone,
        "player": {"x": x, "y": y},
        "session": {"flags": {"quest": flags or {}}, "inventory": {"slots": slots or []}},
    }


class SilphJourneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = silph_journey.load(ROOT)
        cls.warps = {constant: warps_of(constant) for constant in PAD_MAPS}
        cls.doors = all_doors()

    def test_pad_destinations_match_pokered(self):
        published = {(pad["map"], pad["source_index"]): pad for pad in self.plan.pads}
        self.assertEqual(set(published), {(constant, warp["source_index"])
                                          for constant, rows in self.warps.items() for warp in rows})
        for constant, rows in self.warps.items():
            for warp in rows:
                pad = published[(constant, warp["source_index"])]
                self.assertEqual((pad["x"], pad["y"]), (warp["x"], warp["y"]))
                self.assertEqual(pad["dest_warp_index"], warp["dest_warp"])
                if warp["dest_map"] in ("LAST_MAP", "UNUSED_MAP_ED"):
                    self.assertEqual(pad["dest_map"], None if warp["dest_map"] == "LAST_MAP" else "UNUSED_MAP_ED")
                    self.assertIsNone(pad["dest_x"])
                    self.assertIn(pad["kind"], ("exit", "inert"))
                    continue
                dest = self.warps[warp["dest_map"]][warp["dest_warp"] - 1]
                self.assertEqual(pad["dest_map"], warp["dest_map"])
                self.assertEqual((pad["dest_x"], pad["dest_y"]), (dest["x"], dest["y"]))
                self.assertEqual(pad["kind"], "warp")
        inert = [pad for pad in self.plan.pads if pad["kind"] == "inert"]
        self.assertEqual([(pad["map"], pad["x"], pad["y"]) for pad in inert], [("SILPH_CO_11F", 5, 5)])
        elevator = read_asm("scripts/SilphCoElevator.asm")
        table = elevator.split("SilphCoElevatorWarpMaps:", 1)[1].split(".End:", 1)[0]
        expected = [(int(index), name) for index, name in re.findall(r"db\s+(\d+),\s+(SILPH_CO_\w+)", table)]
        self.assertEqual(len(expected), 11)
        self.assertEqual(len(self.plan.elevator), 11)
        cabin = self.warps["SILPH_CO_ELEVATOR"][0]
        for row, (byte, name) in zip(self.plan.elevator, expected):
            warp = self.warps[name][byte]
            self.assertEqual(row["source_warp_byte"], byte)
            self.assertEqual(row["map"], name)
            self.assertEqual((row["x"], row["y"]), (warp["x"], warp["y"]))
            self.assertEqual((row["cabin_x"], row["cabin_y"]), (cabin["x"], cabin["y"]))
        by_key = {(door["map"], door["flag"]): door for door in self.doors}
        self.assertEqual(len(by_key), len(self.doors))
        published_doors = {(door["map"], door["flag"]): door for door in self.plan.doors}
        self.assertEqual(set(published_doors), set(by_key))
        for key, door in by_key.items():
            got = published_doors[key]
            self.assertEqual((got["x"], got["y"]), (door["x"], door["y"]))
            self.assertEqual(got["closed_block"], door["closed"])
            self.assertEqual(got["open_block"], door["open"])

    def test_route_reaches_required_spots_and_avoids_closed_doors(self):
        steps = self.plan.steps
        objects = {constant: {(row["x"], row["y"]) for row in objects_of(constant)} for constant in PAD_MAPS}
        collisions = {file_of(constant): collision_of(file_of(constant)) for constant in PAD_MAPS}
        warps = {}
        for constant, rows in self.warps.items():
            for warp in rows:
                warps[(file_of(constant), warp["x"], warp["y"])] = warp
        previous = None
        for step in steps:
            if previous is not None and step["kind"] in ("walk", "pad"):
                self.assertEqual(step["map"], previous["map"])
                self.assertLessEqual(abs(step["x"] - previous["x"]) + abs(step["y"] - previous["y"]), 1)
            if previous is not None and step["kind"] == "elevator":
                self.assertEqual((step["map"], step["x"], step["y"]),
                                 (previous["map"], previous["x"], previous["y"]))
            if step["kind"] == "walk":
                warp = warps.get((step["map"], step["x"], step["y"]))
                moved = previous is not None and (previous["map"], previous["x"], previous["y"]) != (
                    step["map"], step["x"], step["y"])
                if warp is not None and moved:
                    self.assertEqual(warp["dest_map"], "LAST_MAP")
                self.assertNotIn((step["x"], step["y"]), objects[constant_of(step["map"])])
                self.assertFalse(solid(collisions[step["map"]], step["x"], step["y"]))
            if step["kind"] == "pad":
                warp = warps[(step["map"], step["x"], step["y"])]
                self.assertNotEqual(warp["dest_map"], "LAST_MAP")
                if warp["dest_map"] == "UNUSED_MAP_ED":
                    self.assertEqual(step["dest_map"], "UNUSED_MAP_ED")
                else:
                    dest = self.warps[warp["dest_map"]][warp["dest_warp"] - 1]
                    self.assertEqual(step["dest_map"], warp["dest_map"])
                    self.assertEqual((step["dest_x"], step["dest_y"]), (dest["x"], dest["y"]))
                    self.assertEqual(step["dest_warp"], warp["dest_warp"])
            previous = step
        for door in self.doors:
            cells = door_cells(door)
            entered = [step for step in steps if step["map"] == door["map"] and (step["x"], step["y"]) in cells]
            for step in entered:
                self.assertIn(door["flag"], step["open_doors"])
            if door["flag"] in ROUTE_DOORS:
                self.assertTrue(entered)
                self.assertTrue(any(door["flag"] not in step["open_doors"] for step in steps))
        card = next(row for row in objects_of("SILPH_CO_5F") if "CARD_KEY" in row["tail"])
        rival = next(row for row in objects_of("SILPH_CO_7F") if "SPRITE_BLUE" in row["tail"] or "RIVAL" in row["tail"])
        lapras = objects_of("SILPH_CO_7F")[0]
        giovanni = next(row for row in objects_of("SILPH_CO_11F") if "GIOVANNI" in row["tail"])
        president = objects_of("SILPH_CO_11F")[0]
        self.assertTrue(self.plan.reaches_adjacent("SilphCo5F", card["x"], card["y"]))
        triggers = coord_list(read_asm("scripts/SilphCo7F.asm"), ".RivalEncounterCoordinates:")
        self.assertTrue(any(self.plan.reaches("SilphCo7F", x, y) for x, y in triggers))
        self.assertTrue(self.plan.reaches_adjacent("SilphCo7F", lapras["x"], lapras["y"]))
        giovanni_triggers = coord_list(read_asm("scripts/SilphCo11F.asm"), ".PlayerCoordsArray:")
        self.assertTrue(any(self.plan.reaches("SilphCo11F", x, y) for x, y in giovanni_triggers))
        self.assertTrue(self.plan.reaches_adjacent("SilphCo11F", president["x"], president["y"]))
        self.assertFalse(any(step["kind"] == "pad" and step["map"] == "SilphCo11F"
                             and (step["x"], step["y"]) == (5, 5) for step in steps))
        self.assertTrue(any(step["kind"] == "walk" and step["map"] == "SilphCo11F"
                            and (step["x"], step["y"]) == (5, 5) for step in steps))
        self.assertTrue(any(step["kind"] == "elevator" and step["dest_map"] == "SILPH_CO_3F" for step in steps))
        self.assertEqual(self.plan.actors["card_key"]["id"], card["id"])
        self.assertEqual(self.plan.actors["rival"]["id"], rival["id"])
        self.assertEqual((self.plan.actors["giovanni"]["x"], self.plan.actors["giovanni"]["y"]),
                         (giovanni["x"], giovanni["y"]))

    def test_trainers_rival_giovanni_and_lapras_match_pokered(self):
        visited = {(step["map"], step["x"], step["y"]) for step in self.plan.steps}
        expected = {}
        for constant in SILPH_FLOORS:
            rows = {row["index"]: row for row in objects_of(constant)}
            collision = collision_of(file_of(constant))
            for header in trainer_headers(constant):
                obj = rows[header["object_index"]]
                cells = sight_cells(collision, obj["x"], obj["y"], obj["facing"], header["sight"])
                if any((file_of(constant), x, y) in visited for x, y in cells):
                    expected[obj["id"]] = {
                        "map": file_of(constant), "x": obj["x"], "y": obj["y"], "flag": header["flag"],
                    }
        rival_script = read_asm("scripts/SilphCo7F.asm")
        lapras_level = re.search(r"lb bc,\s*LAPRAS,\s*(\d+)", rival_script)
        self.assertIsNotNone(lapras_level)
        self.assertEqual(int(lapras_level.group(1)), 15)
        self.assertIn("SetEvent EVENT_BEAT_SILPH_CO_RIVAL", rival_script)
        self.assertIn("BIT_GOT_LAPRAS", rival_script)
        giovanni_script = read_asm("scripts/SilphCo11F.asm")
        self.assertIn("SetEvent EVENT_BEAT_SILPH_CO_GIOVANNI", giovanni_script)
        self.assertIn("SetEvent EVENT_GOT_MASTER_BALL", giovanni_script)
        self.assertIn("MASTER_BALL", giovanni_script)
        rival = next(row for row in objects_of("SILPH_CO_7F") if row["index"] == 9)
        giovanni = next(row for row in objects_of("SILPH_CO_11F") if row["sprite"] == "SPRITE_GIOVANNI")
        lapras = next(row for row in objects_of("SILPH_CO_7F") if row["index"] == 1)
        expected[rival["id"]] = {"map": "SilphCo7F", "x": rival["x"], "y": rival["y"],
                                  "flag": "EVENT_BEAT_SILPH_CO_RIVAL"}
        expected[giovanni["id"]] = {"map": "SilphCo11F", "x": giovanni["x"], "y": giovanni["y"],
                                     "flag": "EVENT_BEAT_SILPH_CO_GIOVANNI"}
        published = {row["id"]: row for row in self.plan.required_trainers}
        self.assertEqual(set(published), set(expected))
        for object_id, row in expected.items():
            got = published[object_id]
            self.assertEqual(got["map"], row["map"])
            self.assertEqual((got["x"], got["y"]), (row["x"], row["y"]))
            self.assertEqual(got["flag"], row["flag"])
        self.assertEqual(self.plan.actors["lapras"]["flag"], "BIT_GOT_LAPRAS")
        self.assertEqual((self.plan.actors["lapras"]["x"], self.plan.actors["lapras"]["y"]), (lapras["x"], lapras["y"]))
        self.assertEqual(self.plan.actors["lapras"]["id"], lapras["id"])
        self.assertEqual(self.plan.actors["card_key"]["item"], item_id("CARD_KEY"))
        self.assertEqual(self.plan.actors["president"]["item"], item_id("MASTER_BALL"))
        self.assertIn("EVENT_BEAT_SILPH_CO_RIVAL", self.plan.silph_flags)
        self.assertIn("BIT_GOT_LAPRAS", self.plan.silph_flags)
        self.assertIn("EVENT_BEAT_SILPH_CO_GIOVANNI", self.plan.silph_flags)
        self.assertIn("EVENT_GOT_MASTER_BALL", self.plan.silph_flags)

    def test_sabrina_pads_and_path_reach_her(self):
        gym_warps = {(warp["x"], warp["y"]): warp for warp in self.warps["SAFFRON_GYM"]}
        previous = None
        for step in self.plan.sabrina_steps:
            if previous is not None and step["kind"] in ("walk", "pad"):
                self.assertEqual(step["map"], "SaffronGym")
                self.assertLessEqual(abs(step["x"] - previous["x"]) + abs(step["y"] - previous["y"]), 1)
            if step["kind"] == "pad":
                warp = gym_warps[(step["x"], step["y"])]
                dest = self.warps[warp["dest_map"]][warp["dest_warp"] - 1]
                self.assertEqual(step["dest_map"], "SAFFRON_GYM")
                self.assertEqual((step["dest_x"], step["dest_y"]), (dest["x"], dest["y"]))
            previous = step
        sabrina = objects_of("SAFFRON_GYM")[0]
        self.assertEqual((sabrina["x"], sabrina["y"]), (9, 8))
        self.assertTrue(self.plan.reaches_adjacent("SaffronGym", sabrina["x"], sabrina["y"], self.plan.sabrina_steps))
        script = read_asm("scripts/SaffronGym.asm")
        self.assertIn("SetEvent EVENT_BEAT_SABRINA", script)
        self.assertIn("TM_PSYWAVE", script)
        self.assertIn("SetEvent EVENT_GOT_TM46", script)
        self.assertIn("BIT_MARSHBADGE", script)
        self.assertEqual(self.plan.actors["sabrina"]["source_item"], "TM_PSYWAVE")
        self.assertEqual(self.plan.actors["sabrina"]["item"], item_id("TM_PSYWAVE"))
        self.assertIn("EVENT_BEAT_SABRINA", self.plan.sabrina_flags)
        self.assertIn("BADGE_MARSH", self.plan.sabrina_flags)
        self.assertIn("EVENT_GOT_TM46", self.plan.sabrina_flags)
        visited = {(step["x"], step["y"]) for step in self.plan.sabrina_steps}
        collision = collision_of("SaffronGym")
        rows = {row["index"]: row for row in objects_of("SAFFRON_GYM")}
        expected = {sabrina["id"]}
        for header in trainer_headers("SAFFRON_GYM"):
            obj = rows[header["object_index"]]
            cells = sight_cells(collision, obj["x"], obj["y"], obj["facing"], header["sight"])
            if any(cell in visited for cell in cells):
                expected.add(obj["id"])
                got = next(row for row in self.plan.sabrina_trainers if row["id"] == obj["id"])
                self.assertEqual(got["flag"], header["flag"])
                self.assertEqual((got["x"], got["y"]), (obj["x"], obj["y"]))
        self.assertEqual({row["id"] for row in self.plan.sabrina_trainers}, expected)

    def test_missing_data_and_contradictory_state_fail(self):
        with tempfile.TemporaryDirectory(dir="/var/tmp") as temporary:
            with self.assertRaises(ProtocolError) as missing:
                silph_journey.load(temporary)
        self.assertIn("missing data:", str(missing.exception))
        self.assertIn(temporary, str(missing.exception))
        plan = self.plan
        with self.assertRaises(ProtocolError) as bad:
            plan.require_state({"zone_id": "pokered:SILPH_CO_5F"})
        self.assertIn("game state differs", str(bad.exception))
        door = next(row for row in self.doors if row["flag"] == "EVENT_SILPH_CO_3_UNLOCKED_DOOR2")
        flagged = observe("pokered:SILPH_CO_5F", 9, 14, {door["flag"]: True}, [])
        with self.assertRaises(ProtocolError) as open_without_key:
            plan.require_state(flagged)
        self.assertIn("game state differs", str(open_without_key.exception))
        cell = next(iter(door_cells(door)))
        standing = observe("pokered:SILPH_CO_3F", cell[0], cell[1], {},
                           [{"id": "cardKey", "quantity": 1}])
        with self.assertRaises(ProtocolError) as closed:
            plan.require_state(standing)
        self.assertIn("game state differs", str(closed.exception))
        reward = observe("pokered:SILPH_CO_11F", 0, 0, {"EVENT_GOT_TM46": True}, [])
        with self.assertRaises(ProtocolError) as tm:
            plan.require_state(reward)
        self.assertIn("game state differs", str(tm.exception))
        partial = observe("pokered:CELADON_CITY", 1, 1, {}, [])
        self.assertTrue(plan.pending(partial, "silph-co"))
        self.assertFalse(plan.complete(partial, "silph-co"))

    def test_install_keeps_other_phases(self):
        class Dummy:
            def _run_phase(self, name):
                return "original:" + name

        dummy = Dummy()
        dummy.state = observe("pokered:CELADON_CITY", 1, 1, {}, [])
        before = Dummy._run_phase
        silph_journey.install(Dummy)
        wrapped = Dummy._run_phase
        silph_journey.install(Dummy)
        self.assertIs(Dummy._run_phase, wrapped)
        self.assertIsNot(wrapped, before)
        self.assertEqual(dummy._run_phase("erika"), "original:erika")
        with self.assertRaises(ProtocolError) as unfinished:
            dummy._run_phase("silph-co")
        self.assertIn("silph-co is not finished", str(unfinished.exception))
        from tools.harness.cerulean_journey import CeruleanJourney
        self.assertTrue(callable(CeruleanJourney._phase_silph_co))
        self.assertTrue(callable(CeruleanJourney._phase_sabrina))
        self.assertTrue(callable(CeruleanJourney._phase_mansion))
        self.assertTrue(callable(CeruleanJourney._phase_cinnabar_gym))
