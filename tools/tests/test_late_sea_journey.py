"""Pure-host plans for Surf, Seafoam Strength, and Victory Road.

Expectations come from Source map JSON, coastStory.lua, and story.json.
Pokered is a cross-check. Coordinates are read back from those files.
"""
import os
from pathlib import Path
import unittest

from tools.harness.brock_journey import PHASE_NAMES
from tools.harness.late_sea import (
    DIRS, REGISTERED_PHASES, ProtocolError, active_late_phases, block_cells, coast_tables,
    gaps, install, land_surface, late_handoff, load_index, load_json, load_map, phase_entry,
    phase_exit, require_field_move, solve_holes, story_victory, surf_surface, water_rules,
    _holes_for,
)
from tools.harness.route21_journey import ROUTE21_PHASE, plan_route21
from tools.harness.seafoam_journey import SEAFOAM_PHASE, plan_seafoam
from tools.harness.surf_journey import (
    CINNABAR_PHASE, SURF_PHASE, plan_cinnabar, plan_surf, route20_split_report,
    route20_west_is_split, select_cinnabar_phase, selected_cinnabar_name,
)
from tools.harness.victory_road_journey import VICTORY_PHASE, plan_victory

CARDINAL = {"up": "north", "down": "south", "left": "west", "right": "east"}


def _party():
    return [
        {"species": "squirtle", "moves": ["tackle"]},
        {"species": "lapras", "moves": ["surf", "strength"]},
    ]


def _badges():
    return {"BADGE_SOUL": True, "BADGE_RAINBOW": True}


def _fly_party():
    party = _party()
    party.append({"species": "pidgeot", "moves": ["fly"]})
    return party


def _fly_badges():
    flags = _badges()
    flags["BADGE_THUNDER"] = True
    return flags


class SurfPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan_surf()

    def test_path_walks_land_and_surfs_only_on_water(self):
        index = load_index()
        names = ("FuchsiaCity", "Route19", "Route20")
        maps = {name: load_map(name, index) for name in names}
        tilesets, _pairs = water_rules()
        cursor = (self.plan["entry"]["map"], self.plan["entry"]["x"], self.plan["entry"]["y"], "walking")
        self.assertTrue(land_surface(maps[cursor[0]].terrain(cursor[1], cursor[2])))
        kinds = {"surf-start": 0, "surf-stop": 0, "cross": 0}
        for step in self.plan["steps"]:
            kinds[step["kind"]] = kinds.get(step["kind"], 0) + 1
            origin = maps[cursor[0]]
            if step["kind"] == "cross":
                header = next(item for item in origin.connections if item["direction"] == CARDINAL[step["direction"]])
                other = maps[header["target_header"]]
                adjustment = header["entry_lateral_adjustment_cells"]
                vertical = step["direction"] in ("up", "down")
                if vertical:
                    tx = cursor[1] - origin.padding + adjustment + other.padding
                    ty = other.height - 1 if step["direction"] == "up" else 0
                else:
                    tx = other.width - other.padding - 1 if step["direction"] == "left" else other.padding
                    ty = cursor[2] + adjustment
                self.assertEqual((step["map"], step["x"], step["y"]), (other.name, tx, ty))
            else:
                dx, dy = DIRS[step["direction"]]
                self.assertEqual((step["map"], step["x"], step["y"]), (cursor[0], cursor[1] + dx, cursor[2] + dy))
            terrain = maps[step["map"]].terrain(step["x"], step["y"])
            if step["mode"] == "surfing":
                self.assertTrue(surf_surface(terrain, maps[step["map"]].tileset, tilesets))
            else:
                self.assertTrue(land_surface(terrain))
            self.assertNotIn((step["x"], step["y"]), {(obj["x"], obj["y"]) for obj in maps[step["map"]].objects})
            cursor = (step["map"], step["x"], step["y"], step["mode"])
        self.assertEqual(kinds["surf-start"], 1)
        self.assertEqual(kinds["surf-stop"], 1)
        self.assertGreaterEqual(kinds["cross"], 2)
        self.assertEqual(cursor[3], "walking")
        self.assertEqual(self.plan["exit"]["warp"], self.plan["warp"]["id"])
        warp = next(item for item in maps["Route20"].warps if item["id"] == self.plan["exit"]["warp"])
        self.assertEqual((warp["x"], warp["y"]), (self.plan["exit"]["x"], self.plan["exit"]["y"]))
        self.assertEqual(warp["destination"]["map"], "SEAFOAM_ISLANDS_1F")

    def test_script_names_the_party_member_who_knows_surf(self):
        produced = SURF_PHASE.script(_party(), _badges())
        self.assertEqual(produced["user"]["species"], "lapras")
        self.assertEqual(produced["user"]["party_index"], 2)
        self.assertEqual(produced["user"]["machine"], "hm03")
        field = [command for command in produced["commands"] if isinstance(command, dict)]
        self.assertEqual(len(field), 1)
        self.assertEqual(field[0]["move"], "surf")
        self.assertEqual(field[0]["party_index"], 2)
        start = next(step for step in produced["plan"]["steps"] if step["kind"] == "surf-start")
        self.assertEqual(field[0]["direction"], start["direction"])


class Route21PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan_route21()
        cls.index = load_index()
        cls.maps = {
            name: load_map(name, cls.index)
            for name in ("PalletTown", "Route1", "Route21", "CinnabarIsland")
        }
        cls.tilesets, _pairs = water_rules()

    def test_both_paths_walk_land_and_surf_water_onto_legal_cinnabar(self):
        sea = self.plan["sea"]
        self.assertTrue(sea["shared"])
        self.assertEqual(sea["pallet_surf_sizes"], [16])
        self.assertEqual(sea["route21_surf_sizes"], [16, 25, 1394])
        self.assertEqual(sea["cinnabar_surf_sizes"], [103])
        self.assertEqual(sea["entered_sizes"], [1394])
        self.assertEqual(sea["landing_sizes"], [1394])
        self.assertGreaterEqual(len(sea["landings"]), 1)
        for _route_x, cell in sea["landings"]:
            x, y = cell
            terrain = self.maps["CinnabarIsland"].terrain(x, y)
            self.assertTrue(land_surface(terrain))
            self.assertEqual(self.maps["CinnabarIsland"].collision[y][x], 0)
        for chosen in (self.plan["from_fly"], self.plan["from_checkpoint"]):
            self._assert_walkable(chosen)
        fly = self.plan["from_fly"]
        self.assertEqual(fly["exit"]["map"], "CinnabarIsland")
        self.assertEqual(fly["exit"]["mode"], "walking")
        self.assertEqual(self.plan["from_checkpoint"]["exit"], fly["exit"])

    def test_fly_uses_the_authored_pallet_cell_and_route1_is_the_fallback(self):
        authored = next(
            entry for entry in load_json("Source/data/fieldTravel.json")["fly"]
            if entry["name"] == "PalletTown"
        )
        self.assertEqual(self.plan["fly"]["id"], authored["id"])
        self.assertEqual(self.plan["fly"]["id"], "pokered:PALLET_TOWN")
        self.assertEqual((self.plan["fly"]["x"], self.plan["fly"]["y"]), (authored["x"], authored["y"]))
        arrival = self.plan["from_fly"]["entry"]
        self.assertEqual((arrival["map"], arrival["x"], arrival["y"], arrival["mode"]), (
            "PalletTown", authored["x"], authored["y"], "walking",
        ))
        flown = ROUTE21_PHASE.script(_fly_party(), _fly_badges())
        self.assertEqual(flown["approach"], "fly")
        self.assertEqual(flown["flyer"]["species"], "pidgeot")
        self.assertEqual(flown["commands"][0]["move"], "fly")
        self.assertEqual(flown["commands"][0]["destination"], authored["id"])
        self.assertEqual(flown["user"]["species"], "lapras")
        walked = ROUTE21_PHASE.script(_party(), _badges())
        self.assertIsNone(walked["flyer"])
        self.assertEqual(walked["approach"], "route1")
        self.assertEqual(walked["chosen"]["entry"]["map"], "Route1")
        self.assertFalse(any(
            isinstance(command, dict) and command.get("move") == "fly" for command in walked["commands"]
        ))
        start = walked["chosen"]["entry"]
        route = self.maps["Route1"]
        pallet = self.maps["PalletTown"]
        self.assertEqual(start["y"], route.height - 1)
        header = next(item for item in route.connections if item["direction"] == "south")
        self.assertEqual(header["target_header"], "PalletTown")
        tx = start["x"] - route.padding + header["entry_lateral_adjustment_cells"] + pallet.padding
        self.assertTrue(land_surface(pallet.terrain(tx, 0)))
        self.assertEqual(pallet.collision[0][tx], 0)
        crossed = next(
            step for step in walked["chosen"]["steps"]
            if step["from_map"] == "Route1" and step["map"] == "PalletTown"
        )
        self.assertEqual(crossed["y"], 0)
        self.assertEqual(self.plan["checkpoint"]["map"], "Route1")
        self.assertIn("Route 1 south edge", self.plan["checkpoint"]["reason"])

    def test_selection_follows_the_route20_search_and_resume_order(self):
        report = route20_split_report()
        self.assertIsNone(report["plan"])
        self.assertTrue(report["split"])
        self.assertEqual(route20_west_is_split(), report["plan"] is None)
        self.assertEqual(select_cinnabar_phase(False), "route20-cinnabar")
        self.assertEqual(select_cinnabar_phase(True), "route21-cinnabar")
        expected = select_cinnabar_phase(report["split"])
        self.assertEqual(selected_cinnabar_name(), expected)
        self.assertEqual(active_late_phases(), (
            "surf-route19", "seafoam-strength", expected, "victory-road",
        ))
        self.assertEqual(expected, "route21-cinnabar")
        self.assertEqual(
            late_handoff({"segment": "seafoam-strength", "segment_complete": True}),
            "route21-cinnabar",
        )
        self.assertEqual(
            late_handoff({"segment": "route21-cinnabar", "segment_complete": False}),
            "route21-cinnabar",
        )
        self.assertEqual(
            late_handoff({"segment": "route21-cinnabar", "segment_complete": True}),
            "victory-road",
        )
        self.assertEqual(phase_entry("route21-cinnabar"), "route21-cinnabar-entry")
        self.assertEqual(phase_exit("route21-cinnabar"), "route21-cinnabar-exit")

    def test_missing_surf_badge_or_map_fails_before_the_exit(self):
        with self.assertRaises(ProtocolError) as missing_badge:
            ROUTE21_PHASE.script(_party(), {})
        self.assertIn("soul", str(missing_badge.exception))
        self.assertIn("Source/domain/fieldTravel.lua:6", str(missing_badge.exception))
        with self.assertRaises(ProtocolError) as missing_move:
            ROUTE21_PHASE.script([{"species": "pidgey", "moves": ["gust"]}], {"BADGE_SOUL": True})
        self.assertIn("hm03", str(missing_move.exception))
        journey = _FakeJourney({})
        with self.assertRaises(ProtocolError):
            ROUTE21_PHASE.play(journey)
        self.assertEqual(journey.points, ["route21-cinnabar-entry"])
        for name in ("PalletTown", "Route21", "CinnabarIsland", "Route1"):
            self.assertIn(name, self.index)
        with self.assertRaises(ProtocolError) as absent:
            load_map("Route21Missing")
        self.assertIn("Source/data/sourceMaps.json", str(absent.exception))
        self.assertIn("Route21Missing", str(absent.exception))

    def test_pokered_route21_connections_match_the_source_adjustment(self):
        root = Path(os.environ["POKERED_REFERENCE_DIR"])
        blk = root / "maps" / "Route21.blk"
        self.assertEqual(blk.stat().st_size, 10 * 45)
        header = (root / "data" / "maps" / "headers" / "Route21.asm").read_text()
        self.assertIn("connection north, PalletTown, PALLET_TOWN, 0", header)
        self.assertIn("connection south, CinnabarIsland, CINNABAR_ISLAND, 0", header)
        route = self.maps["Route21"]
        north = next(item for item in route.connections if item["direction"] == "north")
        south = next(item for item in route.connections if item["direction"] == "south")
        self.assertEqual(north["target_header"], "PalletTown")
        self.assertEqual(south["target_header"], "CinnabarIsland")
        self.assertEqual(north["entry_lateral_adjustment_cells"], 0)
        self.assertEqual(south["entry_lateral_adjustment_cells"], 0)

    def _assert_walkable(self, chosen):
        entry = chosen["entry"]
        cursor = (entry["map"], entry["x"], entry["y"], entry["mode"])
        self.assertEqual(cursor[3], "walking")
        self.assertTrue(land_surface(self.maps[cursor[0]].terrain(cursor[1], cursor[2])))
        self.assertEqual(self.maps[cursor[0]].collision[cursor[2]][cursor[1]], 0)
        saw_surf = False
        for step in chosen["steps"]:
            origin = self.maps[cursor[0]]
            if step["map"] != cursor[0]:
                header = next(
                    item for item in origin.connections if item["direction"] == CARDINAL[step["direction"]]
                )
                other = self.maps[header["target_header"]]
                self.assertEqual(other.name, step["map"])
                adjustment = header["entry_lateral_adjustment_cells"]
                if step["direction"] in ("up", "down"):
                    tx = cursor[1] - origin.padding + adjustment + other.padding
                    ty = other.height - 1 if step["direction"] == "up" else 0
                else:
                    tx = other.width - other.padding - 1 if step["direction"] == "left" else other.padding
                    ty = cursor[2] + adjustment
                self.assertEqual((step["x"], step["y"]), (tx, ty))
            else:
                dx, dy = DIRS[step["direction"]]
                self.assertEqual((step["x"], step["y"]), (cursor[1] + dx, cursor[2] + dy))
            terrain = self.maps[step["map"]].terrain(step["x"], step["y"])
            if step["mode"] == "surfing":
                saw_surf = True
                self.assertTrue(surf_surface(terrain, self.maps[step["map"]].tileset, self.tilesets))
            else:
                self.assertTrue(land_surface(terrain))
                self.assertEqual(self.maps[step["map"]].collision[step["y"]][step["x"]], 0)
            self.assertNotIn(
                (step["x"], step["y"]),
                {(obj["x"], obj["y"]) for obj in self.maps[step["map"]].objects},
            )
            cursor = (step["map"], step["x"], step["y"], step["mode"])
        self.assertTrue(saw_surf)
        self.assertEqual(cursor[0], "CinnabarIsland")
        self.assertEqual(cursor[3], "walking")
        self.assertEqual(
            (chosen["exit"]["map"], chosen["exit"]["x"], chosen["exit"]["y"], chosen["exit"]["mode"]),
            cursor,
        )
        landing = chosen["steps"][-1]
        self.assertEqual(landing["map"], "CinnabarIsland")
        self.assertEqual(landing["from_map"], "Route21")


class SeafoamPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan_seafoam()
        cls.tables = coast_tables()
        cls.index = load_index()

    def test_boulder_sequence_stops_both_current_pairs(self):
        flags = set()
        for name in ("SeafoamIslands1F", "SeafoamIslandsB1F", "SeafoamIslandsB2F", "SeafoamIslandsB3F"):
            data = load_map(name, self.index)
            holes = _holes_for(self.tables, data.index["id"])
            self.assertGreaterEqual(len(holes), 1)
            for hole in holes:
                self.assertIn(hole["flag"], self.plan["flags"])
                flags.add(hole["flag"])
            objects = {obj["id"]: obj for obj in data.objects}
            for visit in self.plan["visits"]:
                if visit["map"] != name:
                    continue
                for push in visit["pushes"]:
                    self.assertEqual(abs(push["to"][0] - push["from"][0]) + abs(push["to"][1] - push["from"][1]), 1)
                    self.assertIn(push["boulder"], objects)
                    if push["hole_flag"]:
                        hole = next(item for item in holes if item["flag"] == push["hole_flag"])
                        self.assertEqual(tuple(push["to"]), (hole["x"], hole["y"]))
                        self.assertIn(push["hole_flag"], visit["flags"])
        self.assertTrue(self.plan["currents_clear"])
        self.assertEqual(flags, set(self.plan["flags"]))
        self.assertEqual(self.plan["b4_exit"], self.tables["b4_exit"])
        for pair in ("EVENT_SEAFOAM3_BOULDER1_DOWN_HOLE", "EVENT_SEAFOAM3_BOULDER2_DOWN_HOLE",
                     "EVENT_SEAFOAM4_BOULDER1_DOWN_HOLE", "EVENT_SEAFOAM4_BOULDER2_DOWN_HOLE"):
            self.assertTrue(self.plan["flags"][pair])

    def test_legs_stay_on_open_ground_and_cross_b4(self):
        bridged = False
        for visit in self.plan["visits"]:
            for item in visit["leg"]:
                if item.get("to_map") == "SeafoamIslandsB4F":
                    bridged = True
                if item["kind"] != "walk":
                    self.assertIn("warp", item)
                    continue
                data = load_map(item["map"], self.index)
                holes = {
                    (hole["x"], hole["y"])
                    for hole in _holes_for(self.tables, data.index["id"])
                }
                for step in item["steps"]:
                    x, y = step["to"]
                    self.assertFalse(data.blocked_cell(x, y))
                    self.assertNotIn((x, y), holes)
            self.assertTrue(visit["pushes"])
        self.assertTrue(bridged)
        strengths = [command for command in self.plan["commands"] if isinstance(command, dict) and command.get("move") == "strength"]
        self.assertEqual(len(strengths), len(self.plan["visits"]))

    def test_script_uses_the_strength_user(self):
        produced = SEAFOAM_PHASE.script(_party(), _badges())
        self.assertEqual(produced["user"]["move"], "strength")
        self.assertEqual(produced["user"]["species"], "lapras")
        self.assertEqual(phase_entry(SEAFOAM_PHASE.name), "seafoam-strength-entry")
        self.assertEqual(phase_exit(SEAFOAM_PHASE.name), "seafoam-strength-exit")


class VictoryPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan_victory()
        cls.road, cls.route23 = story_victory()
        cls.index = load_index()

    def _replay(self, data, start, steps, extra=()):
        x, y = start
        allowed = {tuple(cell) for cell in extra}
        for step in steps:
            dx, dy = DIRS[step["direction"]]
            x, y = x + dx, y + dy
            self.assertEqual(tuple(step["to"]), (x, y))
            self.assertTrue(0 <= x < data.width and 0 <= y < data.height)
            if (x, y) not in allowed:
                self.assertEqual(data.collision[y][x], 0)
        return x, y

    def test_switches_and_paths_reach_the_lobby(self):
        by_event = {item["event"]: item for item in self.road["switches"]}
        for floor in self.plan["floors"]:
            data = load_map(floor["map"], self.index)
            warp = next(item for item in data.warps if item["id"] == floor["exit_warp"])
            switch = floor.get("switch") or {}
            extra = floor.get("opened") or ()
            if switch.get("set"):
                authored = next(obj for obj in data.objects if obj["id"] == switch["id"])
                self.assertEqual(tuple(switch["boulder"]), (authored["x"], authored["y"]))
                story = by_event[switch["flag"]]
                self.assertEqual(tuple(switch["to"]), (story["x"], story["y"]))
                self.assertEqual(tuple(switch["pushes"][-1]["to"]), (story["x"], story["y"]))
                start = tuple(switch["player"])
                if not extra:
                    extra = block_cells(story["block"], data.padding)
            else:
                start = tuple(floor["entry"])
            end = self._replay(data, start, floor["path"], extra)
            self.assertEqual(end, (warp["x"], warp["y"]))
        self.assertEqual(self.plan["flags_at_exit_door"], ["EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH1"])
        self.assertNotIn("EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH2", self.plan["flags_at_exit_door"])
        first = self.plan["floors"][0]
        self.assertEqual(first["flag_cleared_on_next_floor"], "EVENT_VICTORY_ROAD_1_BOULDER_ON_SWITCH")
        self.assertIn("endgameStory.lua:1092", first["clear_source"])
        self.assertNotEqual(self.plan["third_entry_warp_id"], self.plan["floors"][2]["exit_warp"])
        self.assertEqual(self.plan["lobby"]["map"], "IndigoPlateauLobby")
        produced = VICTORY_PHASE.script(_party(), _badges())
        self.assertEqual(produced["user"]["machine"], "hm04")

    def test_route23_north_of_the_guards_ends_at_the_lobby_warp(self):
        entry_y = self.plan["route23"]["entry"][1]
        for guard in self.route23["guards"]:
            self.assertGreater(guard["y"], entry_y)
        route = load_map("Route23", self.index)
        plateau = load_map("IndigoPlateau", self.index)
        end = self._replay(route, tuple(self.plan["route23"]["entry"]), self.plan["route23"]["path"])
        self.assertEqual(list(end), self.plan["route23"]["edge"])
        self.assertEqual(end[1], 0)
        header = next(item for item in route.connections if item["direction"] == "north")
        self.assertEqual(header["target_header"], "IndigoPlateau")
        projected_x = end[0] - route.padding + header["entry_lateral_adjustment_cells"] + plateau.padding
        projected_y = plateau.height - 1
        lobby_warp = next(item for item in plateau.warps if item["id"] == self.plan["route23"]["exit"]["warp"])
        self.assertEqual(lobby_warp["destination"]["map"], "INDIGO_PLATEAU_LOBBY")
        from tools.harness.late_sea import project_connection
        self.assertEqual(project_connection(route, end[0], end[1], "up", plateau), (projected_x, projected_y))
        self.assertEqual(list(self.plan["route23"]["projected"]), [projected_x, projected_y])
        lobby_cell = self._replay(plateau, (projected_x, projected_y), self.plan["route23"]["plateau_path"])
        self.assertEqual(lobby_cell, (lobby_warp["x"], lobby_warp["y"]))
        self.assertNotEqual(lobby_warp["destination"]["map"], "LORELEIS_ROOM")
        reset = self.plan["floors"][-1]["route23_reset"]
        self.assertEqual(reset, list(self.route23["reset_events"]))
        self.assertIn("EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH1", reset)


class FailureTests(unittest.TestCase):
    def test_missing_badge_or_hm_names_the_field_move(self):
        missing_badge = require_error([], {}, "surf")
        self.assertIn("soul", str(missing_badge))
        self.assertIn("Source/domain/fieldTravel.lua:6", str(missing_badge))
        missing_move = require_error([{"species": "pidgey", "moves": ["gust"]}], {"BADGE_SOUL": True}, "surf")
        self.assertIn("hm03", str(missing_move))
        missing_strength = require_error([{"species": "pidgey", "moves": ["gust"]}], _badges(), "strength")
        self.assertIn("hm04", str(missing_strength))

    def test_missing_map_names_the_index(self):
        with self.assertRaises(ProtocolError) as caught:
            load_map("NoSuchMap")
        self.assertIn("Source/data/sourceMaps.json", str(caught.exception))

    def test_split_b1_room_cannot_fill_both_holes(self):
        tables = coast_tables()
        data = load_map("SeafoamIslandsB1F")
        holes = _holes_for(tables, data.index["id"])
        actors = [
            {"id": obj["id"], "x": obj["x"], "y": obj["y"]}
            for obj in data.objects
            if obj.get("sprite") == "SPRITE_BOULDER" and obj.get("range_or_facing") == "BOULDER_MOVEMENT_BYTE_2"
        ]
        self.assertEqual(len(holes), 2)
        self.assertEqual(len(actors), 2)
        with self.assertRaises(ProtocolError) as caught:
            solve_holes(data, (4, 2), actors, holes, set())
        self.assertIn("boulder state cannot reach the holes", str(caught.exception))
        self.assertIn("Source/game/coastStory.lua:44", str(caught.exception))

    def test_cinnabar_phase_fails_at_entry_with_the_route20_gap(self):
        with self.assertRaises(ProtocolError) as caught:
            plan_cinnabar()
        text = str(caught.exception)
        self.assertIn("Source/data/zCoast/Route20.json", text)
        self.assertIn("Source/world/sourceMaps.lua:1089", text)
        self.assertIn("maps/Route20.blk", text)
        journey = _FakeJourney()
        with self.assertRaises(ProtocolError):
            CINNABAR_PHASE.play(journey)
        self.assertEqual(journey.points, ["route20-cinnabar-entry"])


class RegistryTests(unittest.TestCase):
    def test_late_phases_resume_after_the_published_route(self):
        self.assertEqual(PHASE_NAMES[-1], "erika")
        self.assertNotIn("surf-route19", PHASE_NAMES)
        report = route20_split_report()
        phases = active_late_phases()
        self.assertEqual(phases[2], select_cinnabar_phase(report["split"]))
        self.assertEqual(selected_cinnabar_name(), phases[2])
        self.assertEqual(select_cinnabar_phase(False), "route20-cinnabar")
        self.assertIn("route20-cinnabar", REGISTERED_PHASES)
        self.assertIn("route21-cinnabar", REGISTERED_PHASES)
        for name in REGISTERED_PHASES:
            self.assertEqual(phase_entry(name), name + "-entry")
            self.assertEqual(phase_exit(name), name + "-exit")
        prior = {"segment": PHASE_NAMES[-1], "segment_complete": True}
        self.assertEqual(late_handoff(prior), phases[0])
        self.assertIsNone(late_handoff({"segment": PHASE_NAMES[-1], "segment_complete": False}))
        cursor = phases[0]
        for name in phases:
            self.assertEqual(late_handoff({"segment": name, "segment_complete": False}), name)
            nxt = late_handoff({"segment": name, "segment_complete": True})
            if name != phases[-1]:
                self.assertEqual(nxt, phases[phases.index(name) + 1])
            else:
                self.assertEqual(nxt, "complete")
            cursor = name
        self.assertEqual(cursor, "victory-road")
        reported = {item["id"]: item for item in gaps()}
        self.assertTrue(reported["route20-west-sea"]["fails_phase"])
        toggle = reported["victory-road-2f-boulder-toggle"]
        self.assertFalse(toggle["fails_phase"])
        self.assertIn("endgameStory.lua:40", toggle["source"])
        self.assertIn("toggleable_objects.asm", toggle["pokered"])

    def test_install_accepts_a_late_segment_and_restores(self):
        from tools.harness import late_sea, restarting
        from tools.harness.brock_journey import BrockJourney
        original_names = restarting._brock_phase_names
        original_continue = BrockJourney.continue_saved
        packet = {
            "schema": 1, "kind": "brock-saved", "build_id": "abc", "session_id": "s",
            "state": {}, "segment": "victory-road", "segment_complete": False,
        }
        self.assertFalse(restarting.packet_keys_ok(packet))
        late_sea._INSTALLED = False
        try:
            install()
            install()
            self.assertIn("victory-road", restarting._brock_phase_names())
            self.assertIn(selected_cinnabar_name(), restarting._brock_phase_names())
            self.assertTrue(restarting.packet_keys_ok(packet))
            self.assertEqual(PHASE_NAMES[-1], "erika")
            self.assertNotIn("seafoam-strength", PHASE_NAMES)
        finally:
            restarting._brock_phase_names = original_names
            BrockJourney.continue_saved = original_continue
            late_sea._INSTALLED = False
        self.assertFalse(restarting.packet_keys_ok(packet))

    def test_pokered_names_the_same_events(self):
        root = Path(os.environ["POKERED_REFERENCE_DIR"])
        events = (root / "constants" / "event_constants.asm").read_text()
        road = (root / "scripts" / "VictoryRoad2F.asm").read_text()
        foam = (root / "scripts" / "SeafoamIslands1F.asm").read_text()
        self.assertIn("EVENT_SEAFOAM1_BOULDER1_DOWN_HOLE", events)
        self.assertIn("EVENT_SEAFOAM4_BOULDER2_DOWN_HOLE", events)
        self.assertIn("EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH1", events)
        self.assertIn("EVENT_VICTORY_ROAD_2_BOULDER_ON_SWITCH1", road)
        self.assertIn("EVENT_SEAFOAM1_BOULDER1_DOWN_HOLE", foam)
        self.assertTrue((root / "maps" / "Route20.blk").is_file())


def require_error(party, flags, move):
    try:
        require_field_move(party, flags, move)
    except ProtocolError as error:
        return error
    raise AssertionError("field move was accepted")


class _FakeJourney:
    def __init__(self, flags=None):
        self.points = []
        self.summary = {}
        self._flags = flags

    def checkpoint(self, label):
        self.points.append(label)

    def flag(self, name):
        if self._flags is not None:
            return bool(self._flags.get(name))
        return name in _badges()

    def party(self):
        return _party()


if __name__ == "__main__":
    unittest.main()
