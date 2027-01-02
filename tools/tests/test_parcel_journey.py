import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from tools.harness.parcel_journey import (
    LAB_ENTRY, LAB_EXIT, LAB_ZONE_ID, PALLET_LAB_DOOR, PALLET_OUTSIDE_LAB, PALLET_ZONE_ID,
    Geometry, ParcelJourney, NAMES, ROUTE1_SOUTH,
    ProtocolError, load_geometry, offline_plan, project_connection,
)

_STARTUP_FILES = (
    "data/zRemainder/PalletTown.json",
    "data/zRemainder/OaksLab.json",
    "data/viridianSlice/Route1.json",
    "data/viridianSlice/ViridianCity.json",
    "data/viridianSlice/ViridianMart.json",
    "data/viridianSlice/ViridianPokecenter.json",
)


class FakeClient:
    def __init__(self):
        self.commands = []
    def send(self, commands, **kwargs):
        self.commands.extend(commands)
        return {"snapshot": {}}


class ParcelPlannerTests(unittest.TestCase):
    def test_empty_sdk_quest_array_is_map_but_malformed_arrays_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            journey = ParcelJourney(FakeClient(), directory, {"name": "parcel-natural"})
            for flags in ([], {}, {"EVENT_GOT_POKEDEX": True}):
                journey.state = {"session": {"flags": {"quest": flags}}}
                self.assertEqual(journey.flag("EVENT_GOT_POKEDEX"), flags == {"EVENT_GOT_POKEDEX": True})
            for flags in ([True], [{"EVENT_GOT_POKEDEX": True}], None, False, {"EVENT_GOT_POKEDEX": 1}):
                journey.state = {"session": {"flags": {"quest": flags}}}
                with self.subTest(flags=flags), self.assertRaises(ProtocolError):
                    journey.flag("EVENT_GOT_POKEDEX")

    def test_parcel_commands_wait_through_a_slow_map_reload(self):
        # A fresh process answers a step in a couple of seconds. The 172.8s
        # Pewter step was measured while the host was out of memory. Parcel
        # commands keep the 180s budget. Other journeys stay at 60.
        forwarded = []

        class Client:
            def send(self, commands, timeout=60, max_frames=1800):
                forwarded.append(timeout)
                return {"snapshot": {}}

        with tempfile.TemporaryDirectory(dir="/var/tmp") as directory:
            journey = ParcelJourney(Client(), directory, {"name": "parcel-natural"})
            journey.send("press a")
        self.assertEqual(forwarded[0], 180)

    def test_pause_item_and_save_follow_actual_option_names_after_dex_unlock(self):
        with tempfile.TemporaryDirectory() as directory:
            journey = ParcelJourney(FakeClient(), directory, {"name": "parcel-natural"})
            selected = []
            journey.select = lambda path, index: selected.append((path, index))
            for options, item_index, save_index in ((["POKEMON", "ITEM", "RED", "SAVE", "CLOSE"], 2, 4),
                    (["POKEDEX", "POKEMON", "ITEM", "RED", "SAVE", "CLOSE"], 3, 5)):
                journey.state = {"pause": {"menu": {"options": options}}}
                journey.pause_option("ITEM");journey.pause_option("SAVE")
                self.assertEqual(selected[-2:], [("pause.selected", item_index), ("pause.selected", save_index)])
            for options in (["SAVE", "SAVE"], ["POKEMON"], ["SAVE", 1], {}):
                journey.state = {"pause": {"menu": {"options": options}}}
                with self.subTest(options=options), self.assertRaises(ProtocolError):
                    journey.pause_option("SAVE")

    def test_real_collision_detour_and_no_path(self):
        model = Geometry("walls", [[0, 1, 0], [0, 1, 0], [0, 0, 0]])
        route = model.path((0, 0), {(2, 0)})
        self.assertEqual([step.destination for step in route], [(0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0)])
        with self.assertRaisesRegex(ProtocolError, "no source-valid"):
            model.path((0, 0), {(2, 0)}, occupied={(1, 2)})

    def test_ledge_one_way_and_occupied_landing(self):
        rules = [{"facing": "SPRITE_FACING_DOWN", "standing_foot_tile": 44, "target_foot_tile": 55, "input": "PAD_DOWN"}]
        model = Geometry("ledge", [[0], [1], [0]], feet=[[44], [55], [44]], rules=rules)
        route = model.path((0, 0), {(0, 2)})
        self.assertEqual([(s.kind, s.destination) for s in route], [("ledge", (0, 2))])
        with self.assertRaises(ProtocolError):
            model.path((0, 2), {(0, 0)})
        with self.assertRaises(ProtocolError):
            model.path((0, 0), {(0, 2)}, occupied={(0, 2)})

    def test_other_doors_cannot_be_shortcuts_and_grass_stays_available(self):
        model = Geometry("doors", [[0, 0, 0], [0, 0, 0]], grass=[[False, True, False], [False] * 3],
                         events={"objects": [], "background_events": [], "warps": [{"x": 1, "y": 0}]})
        self.assertEqual([s.destination for s in model.path((0, 0), {(2, 0)})], [(0, 1), (1, 1), (2, 1), (2, 0)])
        self.assertEqual(model.path((0, 0), {(1, 0)}, allow_warps={(1, 0)})[0].destination, (1, 0))

    def test_natural_guard_rejects_teleport_later_fixture_and_inventory_injection(self):
        with tempfile.TemporaryDirectory() as directory:
            client = FakeClient()
            journey = ParcelJourney(client, directory, {"name": "parcel-natural", "seed": 42})
            for action in ["warp kanto_route1", "battle rattata 2", "encounters off", {"op": "fixture", "options": {"seed": 42}}]:
                with self.subTest(action=action), self.assertRaises(ProtocolError):
                    journey.send(action)
            journey.initializing = True
            with self.assertRaises(ProtocolError):
                journey.reset(inventory={"money": 999, "slots": []})
            self.assertEqual(client.commands, [])
            journey.initializing = False
            journey.send("hold b", "wait 12", "release b")
            self.assertEqual(client.commands, ["hold b", "wait 12", "release b"])

    def test_wild_ready_intro_waits_for_inactive_command_menu_before_run(self):
        with tempfile.TemporaryDirectory() as directory:
            class WarmupClient:
                def __init__(self):
                    self.commands=[]
                    self.state={"root":"battle","battle":{"introPhase":"ready","phase":"command",
                        "trainerName":None,"menu":{"active":False,"options":[],"selected":1,"columns":2}}}
                def send(self, commands, **kwargs):
                    for command in commands:
                        self.commands.append(command)
                        if isinstance(command,dict):
                            self.asserted=command["path"]
                            if command["path"]=="battle.menu.active" and not self.state["battle"]["menu"]["active"]:
                                raise ProtocolError("menu readiness timed out")
                            continue
                        menu=self.state["battle"]["menu"]
                        if command=="wait 2":
                            menu.update(active=True,options=["FIGHT","ITEM","POKEMON","RUN"])
                        elif command=="press right":menu["selected"]=2
                        elif command=="press down":menu["selected"]=4
                        elif command=="press a":
                            if not menu["active"] or menu["selected"]!=4:raise AssertionError("A before actual RUN readiness")
                            self.state={"root":"overworld","last_battle_outcome":{"kind":"run","blackout":False}}
                    return {"snapshot":self.state}
            client=WarmupClient();journey=ParcelJourney(client,directory,{"name":"parcel-natural"});journey.state=client.state
            journey.flee()
            self.assertEqual(client.commands[1],"wait 2")
            self.assertEqual(client.commands[2],{"op":"await","path":"battle.menu.active","equals":True,"frames":60})
            self.assertEqual(client.commands[-3:],["press right","press down","press a"])
            self.assertEqual(journey.summary["wild_encounters"][0]["exit"]["kind"],"run")

    def test_battle_run_selection_supports_expanded_two_column_menu(self):
        with tempfile.TemporaryDirectory() as directory:
            class MenuClient:
                def __init__(self): self.inputs=[];self.selected=1
                def send(self, commands, **kwargs):
                    transitions={(1,"right"):2,(2,"down"):4,(1,"down"):3,(3,"down"):1}
                    for command in commands:
                        direction=command.split()[1];self.inputs.append(direction)
                        self.selected=transitions.get((self.selected,direction),self.selected)
                    return {"snapshot":{"battle":{"menu":{"selected":self.selected,"columns":2,"options":["FIGHT","ITEM","POKEMON","RUN"]}}}}
            client=MenuClient();journey=ParcelJourney(client,directory,{"name":"parcel-natural"})
            journey.state={"battle":{"menu":{"selected":1,"columns":2}}}
            journey.select("battle.menu.selected",4)
            self.assertEqual(client.inputs,["right","down"])

    def test_live_lab_zone_uses_the_padded_oaks_lab_geometry(self):
        # The story warp stores pokered:OAKS_LAB. Leaving still uses the padded lab.
        journey = object.__new__(ParcelJourney)
        sentinel = object()
        journey.models = {"oaks_lab": sentinel}
        journey.state = {"zone_id": LAB_ZONE_ID}
        self.assertEqual(LAB_ZONE_ID, "pokered:OAKS_LAB")
        self.assertIs(journey.model(), sentinel)
        seen = []
        journey.navigate = lambda goals: seen.append(("navigate", goals))
        journey.cross = lambda *args: seen.append(("cross", args))
        journey.leave_lab()
        self.assertEqual(seen, [("navigate", LAB_EXIT), ("cross", ("down", "pallet_town", PALLET_OUTSIDE_LAB))])

    def test_live_pallet_zone_uses_the_padded_pallet_geometry(self):
        # The lab exit stores pokered:PALLET_TOWN. Walking still uses padded Pallet.
        journey = object.__new__(ParcelJourney)
        sentinel = object()
        journey.models = {"pallet_town": sentinel}
        journey.state = {"zone_id": PALLET_ZONE_ID}
        self.assertEqual(PALLET_ZONE_ID, "pokered:PALLET_TOWN")
        self.assertIs(journey.model(), sentinel)

    def test_natural_rejects_outcome_fixture_and_failure_writes_normal_summary(self):
        from tools.harness.parcel_journey import run
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ProtocolError):
                ParcelJourney(FakeClient(), directory, {"rival_fixture": "win"})
            with self.assertRaises(ProtocolError):
                run(FakeClient(), {"journey": {"name": "unknown-parcel"}}, directory)
            report = json.loads((Path(directory) / "journey-summary.json").read_text())
            self.assertFalse(report["ok"])
            self.assertEqual(report["acceptance"], "pending")


@unittest.skipUnless(os.environ.get("PARCEL_BUNDLE_SOURCE"), "set PARCEL_BUNDLE_SOURCE to identified staged build")
class PinnedParcelPlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = Path(os.environ["PARCEL_BUNDLE_SOURCE"])
        cls.models = load_geometry(cls.evidence)

    def test_lab_exit_lands_on_the_imported_pallet_id(self):
        # The door label stays pallet_town. The story map id after the step is imported.
        journey = object.__new__(ParcelJourney)
        journey.models = self.models
        journey.summary = {"navigation": []}
        journey.state = {
            "root": "overworld",
            "zone_id": LAB_ZONE_ID,
            "player": {"x": LAB_EXIT[0], "y": LAB_EXIT[1], "settled": True},
        }

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "zone_id": PALLET_ZONE_ID,
                "player": {"x": PALLET_OUTSIDE_LAB[0], "y": PALLET_OUTSIDE_LAB[1], "settled": True},
            }

        journey.send = send
        journey.drain = lambda: None
        journey.cross("down", "pallet_town", PALLET_OUTSIDE_LAB)
        self.assertEqual(journey.state["zone_id"], PALLET_ZONE_ID)
        self.assertIs(journey.model(), self.models["pallet_town"])

    def test_route_return_lands_on_the_story_pallet(self):
        # KantoSlice sends Route 1 (10, 35) to story pallet_town (9, 0).
        journey = object.__new__(ParcelJourney)
        journey.models = self.models
        journey.summary = {"navigation": []}
        journey.state = {
            "root": "overworld",
            "zone_id": NAMES["Route1"],
            "player": {"x": 10, "y": 35, "settled": True},
        }

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "zone_id": "pallet_town",
                "player": {"x": 9, "y": 0, "settled": True},
            }

        journey.send = send
        journey.drain = lambda: None
        journey.cross("down", "pallet_town", (9, 0))
        self.assertEqual(journey.state["zone_id"], "pallet_town")
        self.assertIs(journey.model(), self.models["pallet_town"].story)

    def test_story_return_enters_oaks_lab_not_the_imported_id(self):
        # maps.lua story door (12, 11) publishes oaks_lab (6, 10), not pokered:OAKS_LAB.
        journey = object.__new__(ParcelJourney)
        journey.models = self.models
        journey.summary = {"navigation": []}
        journey.config = {}
        journey.state = {
            "root": "overworld",
            "overworld": "explore",
            "zone_id": "pallet_town",
            "player": {"x": 12, "y": 12, "settled": True},
            "npcs": [],
            "session": {"flags": {"quest": {}}, "inventory": {"slots": []}},
        }
        seen = {"navigations": 0}
        real_navigate = ParcelJourney.navigate.__get__(journey, ParcelJourney)

        def navigate(goals, transition=None):
            seen["navigations"] += 1
            if seen["navigations"] < 3:
                return None
            return real_navigate(goals, transition)

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "overworld": "explore",
                "zone_id": "oaks_lab",
                "player": {"x": 6, "y": 10, "settled": True},
                "npcs": [],
                "session": journey.state["session"],
            }

        journey.navigate = navigate
        journey.cross = lambda *_args, **_kwargs: None
        journey.send = send
        journey.drain = lambda: None
        journey.interact = lambda **_kwargs: None
        journey.checkpoint = lambda _label: None
        journey.flag = lambda name: name in {"EVENT_OAK_GOT_PARCEL", "EVENT_GOT_POKEDEX"}
        journey.quantity = lambda _item: 0
        journey.return_to_oak()
        self.assertEqual(journey.state["zone_id"], "oaks_lab")
        self.assertIs(journey.model(), self.models["oaks_lab"])

    def test_story_lab_exit_returns_to_story_pallet(self):
        journey = object.__new__(ParcelJourney)
        journey.models = self.models
        journey.summary = {"navigation": []}
        journey.config = {}
        journey.state = {
            "root": "overworld",
            "overworld": "explore",
            "zone_id": "oaks_lab",
            "player": {"x": LAB_EXIT[0], "y": LAB_EXIT[1], "settled": True},
            "npcs": [],
        }

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "overworld": "explore",
                "zone_id": "pallet_town",
                "player": {"x": PALLET_OUTSIDE_LAB[0], "y": PALLET_OUTSIDE_LAB[1], "settled": True},
                "npcs": [],
            }

        journey.send = send
        journey.drain = lambda: None
        journey.leave_lab()
        self.assertEqual(journey.state["zone_id"], "pallet_town")
        self.assertIs(journey.model(), self.models["pallet_town"].story)

    def test_imported_lab_exit_still_publishes_the_pokered_pallet(self):
        journey = object.__new__(ParcelJourney)
        journey.models = self.models
        journey.summary = {"navigation": []}
        journey.config = {}
        journey.state = {
            "root": "overworld",
            "overworld": "explore",
            "zone_id": LAB_ZONE_ID,
            "player": {"x": LAB_EXIT[0], "y": LAB_EXIT[1], "settled": True},
            "npcs": [],
        }

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "overworld": "explore",
                "zone_id": PALLET_ZONE_ID,
                "player": {"x": PALLET_OUTSIDE_LAB[0], "y": PALLET_OUTSIDE_LAB[1], "settled": True},
                "npcs": [],
            }

        journey.send = send
        journey.drain = lambda: None
        journey.leave_lab()
        self.assertEqual(journey.state["zone_id"], PALLET_ZONE_ID)
        self.assertIs(journey.model(), self.models["pallet_town"])

    def test_story_pallet_north_uses_the_authored_gap(self):
        # Story (9, 0) goes to Route 1 (10, 35). Imported (10, 0) stays on the source header.
        journey = object.__new__(ParcelJourney)
        journey.models = self.models
        journey.summary = {"navigation": []}
        journey.config = {}
        journey.state = {
            "root": "overworld",
            "overworld": "explore",
            "zone_id": "pallet_town",
            "player": {"x": 9, "y": 0, "settled": True},
            "npcs": [],
        }
        seams = {"done": False}
        real_navigate = ParcelJourney.navigate.__get__(journey, ParcelJourney)
        real_cross = ParcelJourney.cross.__get__(journey, ParcelJourney)

        def navigate(goals, transition=None):
            if seams["done"]:
                return None
            return real_navigate(goals, transition)

        def cross(direction, zone, destination):
            if seams["done"]:
                return None
            real_cross(direction, zone, destination)
            seams["done"] = True

        def send(*commands):
            text = " ".join(str(command) for command in commands)
            direction = next((word for word in text.split() if word in {"up", "down", "left", "right"}), None)
            if direction is None:
                return
            x, y = journey.position()
            if journey.state["zone_id"] == "pallet_town" and direction == "up" and y == 0 and x in (9, 10):
                journey.state["zone_id"] = NAMES["Route1"]
                journey.state["player"] = {"x": x + 1, "y": 35, "settled": True}
                return
            delta = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[direction]
            journey.state["player"] = {"x": x + delta[0], "y": y + delta[1], "settled": True}

        journey.navigate = navigate
        journey.cross = cross
        journey.send = send
        journey.drain = lambda: None
        journey.north_to_city()
        self.assertEqual(journey.state["zone_id"], NAMES["Route1"])
        self.assertEqual(journey.position(), (10, 35))

    def test_brock_lab_exit_publishes_the_imported_pallet_id(self):
        # Brock shares the parcel lab door. The live id is pokered:PALLET_TOWN.
        from tools.harness.brock_journey import BrockJourney
        journey = object.__new__(BrockJourney)
        journey.models = self.models
        journey.state = {
            "root": "overworld",
            "zone_id": LAB_ZONE_ID,
            "player": {"x": LAB_EXIT[0], "y": LAB_EXIT[1], "settled": True},
        }

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "zone_id": PALLET_ZONE_ID,
                "player": {"x": PALLET_OUTSIDE_LAB[0], "y": PALLET_OUTSIDE_LAB[1], "settled": True},
            }

        journey.send = send
        journey.drain = lambda: None
        journey.cross("down", "pallet_town", PALLET_OUTSIDE_LAB)
        self.assertEqual(journey.state["zone_id"], PALLET_ZONE_ID)
        self.assertEqual(journey.position(), PALLET_OUTSIDE_LAB)

    def test_brock_north_uses_the_shared_pallet_gap(self):
        # Brock walks the parcel sequence. The imported town and the story
        # town do not share a north cell, and Brock must not keep a second copy.
        from tools.harness.brock_journey import BrockJourney

        def walk(zone_id, expected):
            journey = object.__new__(BrockJourney)
            journey.state = {
                "zone_id": zone_id,
                "player": {"x": 12, "y": 12, "settled": True},
            }
            goals = []

            def navigate(goal, transition=None):
                goals.append(goal)
                journey.state["player"] = {"x": goal[0], "y": goal[1], "settled": True}

            def cross(direction, zone, destination):
                journey.state["zone_id"] = zone
                journey.state["player"] = {"x": destination[0], "y": destination[1], "settled": True}

            journey.navigate = navigate
            journey.cross = cross
            journey.flag = lambda name: True
            journey.north_to_city()
            self.assertEqual(goals[0], expected)

        walk(PALLET_ZONE_ID, (10, 0))
        walk("pallet_town", (9, 0))

    def test_brock_story_north_uses_the_authored_seam(self):
        # The header from story (9, 0) is blocked. The seam arrives at (10, 35).
        from tools.harness.brock_journey import BrockJourney
        journey = object.__new__(BrockJourney)
        journey.models = self.models
        journey.state = {
            "root": "overworld",
            "zone_id": "pallet_town",
            "player": {"x": 9, "y": 0, "settled": True},
        }

        def send(*_commands):
            journey.state = {
                "root": "overworld",
                "zone_id": NAMES["Route1"],
                "player": {"x": ROUTE1_SOUTH[0], "y": ROUTE1_SOUTH[1], "settled": True},
            }

        journey.send = send
        journey.drain = lambda: None
        journey.cross("up", NAMES["Route1"], ROUTE1_SOUTH)
        self.assertEqual(journey.state["zone_id"], NAMES["Route1"])
        self.assertEqual(journey.position(), ROUTE1_SOUTH)

    def test_all_required_source_routes_exist_and_south_route_uses_real_ledges(self):
        plan = offline_plan(self.evidence)
        self.assertFalse(plan["ok"])
        self.assertEqual(len(plan["segments"]), 11)
        south = next(s for s in plan["segments"] if s["zone_id"] == NAMES["Route1"] and s["origin"] == (10, 0))
        self.assertTrue(any(s["kind"] == "ledge" for s in south["source_steps"]))
        self.assertLess(sum(len(s["source_steps"]) for s in plan["segments"]), 400)

    def test_original_counter_reaches_clerk_and_nurse_without_crossing_walls(self):
        mart, center = self.models[NAMES["ViridianMart"]], self.models[NAMES["ViridianPokecenter"]]
        self.assertEqual(mart.approaches((2, 5))[(4, 5)], "left")
        self.assertEqual(center.approaches((3, 1))[(3, 3)], "up")
        self.assertEqual(mart.path((5, 6), set(mart.approaches((2, 5))), occupied={(2, 5), (7, 5), (5, 3)})[-1].destination, (4, 5))
        self.assertTrue(all(mart.collision[s.destination[1]][s.destination[0]] == 0 for s in mart.path((5, 6), {(4, 5)})))

    def test_source_header_offsets_custom_pallet_seam_and_invalid_exits(self):
        route, city = NAMES["Route1"], NAMES["ViridianCity"]
        for x in (10, 11):
            target, point = project_connection(self.models, PALLET_ZONE_ID, (x, 0), "up")
            self.assertEqual((target, point), (route, (x, 35)))
            # Route 1 south is the authored seam, one cell west of the header.
            self.assertEqual(project_connection(self.models, target, point, "down"), ("pallet_town", (x - 1, 0)))
        self.assertEqual(project_connection(self.models, "pallet_town", (9, 0), "up"), (route, (10, 35)))
        self.assertEqual(project_connection(self.models, "pallet_town", (10, 0), "up"), (route, (11, 35)))
        self.assertEqual(project_connection(self.models, route, (10, 0), "up"), (city, (20, 35)))
        self.assertEqual(
            project_connection(self.models, LAB_ZONE_ID, LAB_EXIT, "down"),
            ("pallet_town", PALLET_OUTSIDE_LAB),
        )
        with self.assertRaises(ProtocolError):
            project_connection(self.models, PALLET_ZONE_ID, (9, 0), "up")
        self.assertEqual(project_connection(self.models, city, (20, 35), "down"), (route, (10, 0)))
        with self.assertRaises(ProtocolError):
            project_connection(self.models, city, (19, 0), "up")
        with self.assertRaises(ProtocolError):
            project_connection(self.models, route, (10, 10), "up")

    def _stage_startup(self, root):
        manifest = {}
        for relative in _STARTUP_FILES:
            raw = (self.evidence / "Source" / relative).read_bytes()
            target = root / "Source" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            manifest[relative] = hashlib.sha256(raw).hexdigest()
        (root / "source-manifest.json").write_text(json.dumps(manifest))
        return root

    def _rewrite_startup(self, root, filename, mutate):
        relative = "data/zRemainder/" + filename
        data = json.loads((root / "Source" / relative).read_text())
        mutate(data)
        raw = json.dumps(data).encode()
        (root / "Source" / relative).write_bytes(raw)
        manifest = json.loads((root / "source-manifest.json").read_text())
        manifest[relative] = hashlib.sha256(raw).hexdigest()
        (root / "source-manifest.json").write_text(json.dumps(manifest))

    def test_malformed_source_and_changed_authored_hash_fail_before_input(self):
        # The authored maps.lua hash is gone with the hand-authored rows.
        # Startup still fails before any input when the imported body is wrong.
        lab, pallet = self.models["oaks_lab"], self.models["pallet_town"]
        self.assertEqual(sorted((door["x"], door["y"]) for door in lab.doors), [(5, 11), (6, 11)])
        self.assertEqual(lab.collision[LAB_EXIT[1]][LAB_EXIT[0]], 0)
        self.assertEqual((PALLET_LAB_DOOR["x"], PALLET_LAB_DOOR["y"]), (12, 11))
        self.assertEqual(pallet.collision[PALLET_LAB_DOOR["y"]][PALLET_LAB_DOOR["x"]], 0)
        self.assertEqual(pallet.collision[0][9], 1)
        self.assertNotIn("pallet_story", self.models)
        self.assertEqual(pallet.story.collision[0][9], 0)
        self.assertEqual(pallet.collision[0][10], 0)
        plan = offline_plan(self.evidence)
        origins = [(segment["zone_id"], segment["origin"]) for segment in plan["segments"]]
        self.assertIn(("oaks_lab", LAB_EXIT), origins)
        self.assertIn(("pallet_town", PALLET_OUTSIDE_LAB), origins)
        self.assertIn(("oaks_lab", LAB_ENTRY), origins)
        data = json.loads((self.evidence / "Source/data/viridianSlice/Route1.json").read_text())
        data["source_revision"] = "unreviewed"
        with self.assertRaises(ProtocolError):
            Geometry.imported(data)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Source/data").mkdir(parents=True)
            (root / "source-manifest.json").write_text("{}")
            with self.assertRaisesRegex(ProtocolError, "missing/changed"):
                load_geometry(root)

        def flip_collision(body):
            body["collision"][2][2] ^= 1

        def block_door(body):
            # Pad 1 places the west exit at raw (4, 11). A new blocked tile
            # keeps the other cells in agreement with their terrain.
            grid = json.loads(json.dumps(body["grids"][0]))
            grid["terrain"] = dict(grid["terrain"], land_passable=False)
            body["grids"].append(grid)
            body["tile_ids"][11][4] = len(body["grids"])
            body["collision"][11][4] = 1

        def shift_warp(body):
            body["events"]["warps"][0]["x"] += 3

        faults = (
            ("PalletTown.json", flip_collision, "collision disagrees"),
            ("OaksLab.json", block_door, "blocks a door"),
            ("OaksLab.json", shift_warp, "warp disagrees"),
        )
        for filename, mutate, message in faults:
            with self.subTest(fault=message), tempfile.TemporaryDirectory() as directory:
                staged = self._stage_startup(Path(directory))
                self._rewrite_startup(staged, filename, mutate)
                with self.assertRaisesRegex(ProtocolError, message):
                    load_geometry(staged)


class EarlyHouseVisitTests(unittest.TestCase):
    """The Brock path visits four houses. The simulator run is later."""

    def test_authored_pages_and_cries_match_the_visit(self):
        from tools.harness.early_house_journey import PARKED, VISITS
        from tools.tests.test_early_house_npcs import TALKS
        root = Path(__file__).resolve().parents[2]
        dialogue = json.loads((root / "Source/data/zRemainder/dialogue.json").read_text())["texts"]
        events = json.loads((root / "Source/data/zRemainder/events.json").read_text())["events"]
        pinned = {event_id: (fragment, cry) for event_id, fragment, cry in TALKS}
        seen = []
        for house in VISITS:
            self.assertNotIn(house["zone"], PARKED)
            self.assertNotIn(house["city"], PARKED)
            for event_id, fragment, cry in house["talks"]:
                seen.append(event_id)
                self.assertEqual(pinned[event_id], (fragment, cry))
                steps = events[event_id]["steps"]
                label = next(step["labels"][0] for step in steps if step["op"] == "dialog")
                page = " ".join(
                    row["text"].replace("#", "POK\u00e9").replace("@", "")
                    for row in dialogue[label]["recipe"] if "text" in row
                )
                self.assertIn(fragment, page)
                species = [step.get("species") for step in steps if step.get("cue") == "cry"]
                if cry is None:
                    self.assertEqual(species, [])
                else:
                    self.assertEqual(species, [cry])
        self.assertEqual(len(seen), 11)
        self.assertNotIn("pokered:CERULEAN_TRADE_HOUSE:objects:1", seen)

    def test_house_geometry_comes_from_the_city_door_data(self):
        from tools.harness.early_house_journey import VISITS, geometry_from_source
        root = Path(__file__).resolve().parents[2]
        driver = (root / "tools/harness/early_house_journey.py").read_text(encoding="utf-8")
        self.assertNotRegex(driver, r"\(\d+,\s*\d+\)")
        cities = {
            "pokered:VIRIDIAN_CITY": json.loads((root / "Source/data/viridianSlice/ViridianCity.json").read_text()),
            "pokered:PEWTER_CITY": json.loads((root / "Source/data/pewterSlice/PewterCity.json").read_text()),
        }
        for house in VISITS:
            data = json.loads((root / "Source" / house["file"]).read_text())
            model = geometry_from_source(data)
            self.assertEqual(model.source_data["source_map_constant"], house["map"])
            self.assertGreater(model.padding, 0)
            ids = [event["id"] for event in model.events["objects"]]
            self.assertEqual(ids, [row[0] for row in house["talks"]])
            self.assertTrue(any(
                warp["destination"].get("map") == house["map"]
                for warp in cities[house["city"]]["events"]["warps"]
            ))
            self.assertTrue(all(
                warp["destination"].get("kind") == "last_outdoor_map"
                for warp in model.events["warps"]
            ))

    def test_visit_enters_talks_and_leaves_before_the_next_road(self):
        import inspect
        from tools.harness.brock_journey import BrockJourney, MAPS
        from tools.harness.early_house_journey import VISITS, talk, visit_early_houses
        from tools.harness import early_house_journey as houses
        source = inspect.getsource(BrockJourney.natural)
        viridian = source.index("visit_early_houses(self, PARCEL_NAMES['ViridianCity'])")
        north = source.index("self.navigate((18,0))")
        returned = source.index("self.return_to_pewter()")
        pewter = source.index("visit_early_houses(self, MAPS['PewterCity'])")
        gym = source.index("self.warp(MAPS['PewterGym'])")
        self.assertLess(viridian, north)
        self.assertLess(returned, pewter)
        self.assertLess(pewter, gym)
        self.assertNotIn("visit_early_houses", inspect.getsource(BrockJourney.__bases__[0].natural))

        class Fake:
            def __init__(self):
                self.calls = []
                self.summary = {}
                self.config = {}
                self.models = {house["zone"]: object() for house in VISITS}
                self.state = {"zone_id": "pokered:VIRIDIAN_CITY"}

            def warp(self, zone):
                self.calls.append(("warp", zone))
                self.state["zone_id"] = zone

            def require(self, **kwargs):
                self.calls.append(("require", kwargs.get("zone_id")))
                if kwargs.get("zone_id") != self.state["zone_id"]:
                    raise AssertionError(kwargs)

            def checkpoint(self, name):
                self.calls.append(("checkpoint", name))

        fake = Fake()
        original = houses.talk
        houses.talk = lambda journey, source_id, fragment, cry: journey.calls.append(
            ("talk", journey.state["zone_id"], source_id, fragment, cry))
        try:
            visit_early_houses(fake, "pokered:VIRIDIAN_CITY")
        finally:
            houses.talk = original
        zones = [house["zone"] for house in VISITS if house["city"] == "pokered:VIRIDIAN_CITY"]
        self.assertEqual([call[1] for call in fake.calls if call[0] == "warp"], [
            zones[0], "pokered:VIRIDIAN_CITY", zones[1], "pokered:VIRIDIAN_CITY"])
        talks = [call for call in fake.calls if call[0] == "talk"]
        self.assertEqual([call[2] for call in talks], [
            row[0] for house in VISITS if house["city"] == "pokered:VIRIDIAN_CITY" for row in house["talks"]])
        self.assertEqual(talks[2][4], "spearow")
        self.assertIn(("checkpoint", "early-house-viridian-nickname-house"), fake.calls)
        with self.assertRaises(ProtocolError):
            visit_early_houses(fake, "pokered:PALLET_TOWN")
        self.assertEqual(MAPS["PewterCity"], "pokered:PEWTER_CITY")
        self.assertIs(talk, houses.talk)

    def test_a_missing_cry_fails_and_a_present_cry_is_kept(self):
        from tools.harness.early_house_journey import geometry_from_source, talk
        root = Path(__file__).resolve().parents[2]
        data = json.loads((root / "Source/data/zRemainder/PewterNidoranHouse.json").read_text())
        model = geometry_from_source(data)
        source_id = "pokered:PEWTER_NIDORAN_HOUSE:objects:1"
        obj = next(event for event in model.events["objects"] if event["id"] == source_id)
        approaches = model.approaches((obj["x"], obj["y"]))
        point, facing = next(iter(approaches.items()))

        class Fake:
            def __init__(self, gaps):
                self.model_obj = model
                self.summary = {}
                self.config = {"max_steps": 5}
                self.sent = []
                self.state = {
                    "zone_id": model.name, "root": "overworld", "overworld": "explore",
                    "player": {"x": point[0], "y": point[1], "facing": facing, "settled": True},
                    "npcs": [], "event": {"id": "none", "audio_gaps": []},
                }
                self.gaps = gaps

            def model(self):
                return self.model_obj

            def position(self):
                return self.state["player"]["x"], self.state["player"]["y"]

            def occupied(self):
                return set()

            def require(self, **kwargs):
                return None

            def send(self, *commands):
                self.sent.extend(commands)
                if "press a" in commands:
                    self.state["root"] = "dialog"
                    self.state["event"] = {"id": source_id, "audio_gaps": self.gaps}

            def dialog(self):
                self.state["root"] = "overworld"

        cried = Fake([{"cue": "cry", "species": "nidoranM"}])
        talk(cried, source_id, "NIDORAN: Bowbow!", "nidoranM")
        self.assertEqual(cried.summary["early_houses"][0]["cry"], "nidoranM")
        self.assertEqual(cried.summary["early_houses"][0]["text"], "NIDORAN: Bowbow!")
        quiet = Fake([])
        with self.assertRaisesRegex(ProtocolError, "house cry nidoranM missing"):
            talk(quiet, source_id, "NIDORAN: Bowbow!", "nidoranM")


class BrockSegmentTests(unittest.TestCase):
    def test_forty_segment_groups_validate_and_forty_one_do_not(self):
        from tools.harness.brock_journey import MAX_PROCESS_GROUPS, brock_segment_scenario
        from tools.harness.restarting import validate
        self.assertEqual(MAX_PROCESS_GROUPS, 40)
        validate(brock_segment_scenario())
        validate(brock_segment_scenario(40))
        groups = [{'journey': {'name': 'brock-natural', 'segment': 'brock'}}]
        groups += [{'restart': True, 'journey': {'name': 'brock-continue', 'segment': 'brock'}} for _ in range(40)]
        with self.assertRaisesRegex(ProtocolError, '2..40'):
            validate({'processes': groups})

    def test_segment_is_refused_off_the_brock_route_and_the_old_pair_still_validates(self):
        from tools.harness.restarting import validate
        with self.assertRaisesRegex(ProtocolError, 'segment is only the Brock menu-save route'):
            validate({'processes': [
                {'journey': {'name': 'brock-natural', 'segment': 'parcel'}},
                {'restart': True, 'journey': {'name': 'brock-continue', 'segment': 'brock'}},
            ]})
        with self.assertRaisesRegex(ProtocolError, 'segment is only the Brock menu-save route'):
            validate({'processes': [
                {'journey': {'name': 'npc-motion-save', 'segment': 'brock', 'location': 'viridian'}},
                {'restart': True, 'journey': {'name': 'npc-motion-continue', 'segment': 'brock', 'location': 'viridian'}},
            ]})
        validate({'processes': [
            {'journey': {'name': 'brock-natural'}},
            {'restart': True, 'journey': {'name': 'brock-continue'}},
        ]})

    def test_identity_problems_names_the_saved_fields(self):
        from tools.harness.brock_journey import identity_problems
        state = {
            'zone_id': 'pokered:VIRIDIAN_CITY',
            'player': {'x': 1, 'y': 2, 'facing': 'down'},
            'party': {'members': [{'species': 'squirtle', 'hp': 20}], 'active': 1},
            'inventory': {'money': 2975, 'slots': [{'id': 'pokeBall', 'quantity': 1}]},
            'flags': {'quest': {'EVENT_GOT_POKEDEX': True}, 'trainers': {'authored:oaks_lab:npc:2': True}},
        }
        self.assertEqual(identity_problems(state, json.loads(json.dumps(state))), [])
        changed = json.loads(json.dumps(state))
        changed['zone_id'] = 'pokered:ROUTE_1'
        self.assertIn('map', identity_problems(state, changed))
        changed = json.loads(json.dumps(state)); changed['player']['x'] = 4
        self.assertIn('position', identity_problems(state, changed))
        changed = json.loads(json.dumps(state)); changed['party']['members'][0]['species'] = 'pikachu'
        self.assertIn('party', identity_problems(state, changed))
        changed = json.loads(json.dumps(state)); changed['party']['members'][0]['hp'] = 7
        problems = identity_problems(state, changed)
        self.assertIn('party', problems)
        self.assertIn('hp', problems)
        changed = json.loads(json.dumps(state)); changed['inventory']['money'] = 10
        problems = identity_problems(state, changed)
        self.assertIn('money', problems)
        self.assertNotIn('items', problems)
        changed = json.loads(json.dumps(state)); changed['inventory']['slots'][0]['quantity'] = 2
        self.assertIn('items', identity_problems(state, changed))
        changed = json.loads(json.dumps(state)); changed['flags']['quest']['EVENT_GOT_POKEDEX'] = False
        self.assertIn('story flags', identity_problems(state, changed))

    def test_lab_witness_accepts_the_won_lab_and_rejects_each_miss(self):
        from tools.harness.brock_journey import LAB_RIVAL_ID, lab_witness
        trainers = {LAB_RIVAL_ID: True}
        self.assertEqual(lab_witness(3000, 3175, trainers, 'done', False, messages=[]), [])
        self.assertTrue(lab_witness(3000, 3000, trainers, 'done', False))
        self.assertTrue(lab_witness(3000, 3175, {}, 'done', False))
        self.assertTrue(lab_witness(3000, 3175, trainers, 'goodbye', False))
        self.assertTrue(lab_witness(3000, 3175, trainers, 'done', True))

    def test_slice_clock_holds_a_new_battle_before_the_six_minute_yield(self):
        from tools.harness.brock_journey import should_yield
        from tools.harness.brock_journey import (
            MAX_SEGMENT_SECONDS, growth_reaches_headroom, segment_limit_seconds,
        )
        self.assertFalse(should_yield(60))
        self.assertTrue(should_yield(360))
        self.assertFalse(should_yield(299, battle=True))
        self.assertTrue(should_yield(300, battle=True))
        self.assertFalse(should_yield(360, limit=MAX_SEGMENT_SECONDS))
        self.assertTrue(should_yield(MAX_SEGMENT_SECONDS, limit=MAX_SEGMENT_SECONDS))
        self.assertFalse(should_yield(301, battle=True, limit=MAX_SEGMENT_SECONDS))
        self.assertTrue(should_yield(MAX_SEGMENT_SECONDS, battle=True, limit=MAX_SEGMENT_SECONDS))
        headroom = 6 * 1024 ** 3
        self.assertEqual(segment_limit_seconds(headroom, 100 * 1024 ** 2), MAX_SEGMENT_SECONDS)
        fast = 1024 ** 3
        limited = segment_limit_seconds(headroom, fast)
        self.assertEqual(limited, ((headroom * 7) // 10 * 60) // fast)
        self.assertLess(limited, 360)
        self.assertEqual(segment_limit_seconds(headroom, 0), MAX_SEGMENT_SECONDS)
        self.assertIsNone(segment_limit_seconds(True, 1))
        self.assertIsNone(segment_limit_seconds(headroom, -1))
        self.assertFalse(growth_reaches_headroom(0, 699, 1000))
        self.assertTrue(growth_reaches_headroom(0, 700, 1000))

    def test_segment_fight_cap_stops_at_six_or_sixty_percent(self):
        from tools.harness.brock_journey import (
            CATCH_SAVE_BYTES, FIGHT_STEP_BYTES, FIRST_INTRO_BYTES, SEGMENT_FIGHT_CAP,
            BrockJourney, SegmentYield, segment_fight_cost, segment_fight_limit, segment_room_bytes,
        )
        # a1575d21 fight 8 and its catch-through-dialog, and the higher first intro.
        self.assertEqual(FIGHT_STEP_BYTES, 4226247819 - 3804267282)
        self.assertEqual(FIRST_INTRO_BYTES, 2195802030)
        self.assertEqual(CATCH_SAVE_BYTES, 6039797760 - 4924180004)
        self.assertGreaterEqual(FIGHT_STEP_BYTES, 4248796397 - 3835405795)
        headroom = 7158722560
        room = segment_room_bytes(headroom)
        self.assertEqual(room, headroom * 60 // 100)
        self.assertLessEqual(segment_fight_cost(3), room)
        self.assertGreater(segment_fight_cost(4), room)
        self.assertEqual(segment_fight_limit(headroom), 3)
        self.assertLess(segment_fight_limit(headroom), SEGMENT_FIGHT_CAP)
        wide = (segment_fight_cost(SEGMENT_FIGHT_CAP) * 100 + 59) // 60
        self.assertEqual(segment_fight_limit(wide), SEGMENT_FIGHT_CAP)
        tight = (segment_fight_cost(1) * 100 // 60) - 1
        self.assertEqual(segment_fight_limit(tight), 0)
        self.assertEqual(segment_fight_limit(None), SEGMENT_FIGHT_CAP)
        self.assertIsNone(segment_fight_limit(True))
        self.assertIsNone(segment_fight_limit(0))
        self.assertIsNone(segment_fight_limit(-1))
        self.assertIsNone(segment_fight_cost(True))
        journey = BrockJourney.__new__(BrockJourney)
        journey.config = {'segment': 'brock', 'segment_headroom': None}
        journey.state = {'root': 'overworld'}
        journey._slice_started = 0
        journey._segment_fights = 0
        journey._segment_yield_pending = False
        journey._slice_due = lambda battle=False: False
        journey.segment_gate()
        journey._segment_fights = SEGMENT_FIGHT_CAP
        with self.assertRaises(SegmentYield):
            journey.segment_gate()
        journey._segment_fights = 0
        journey._segment_yield_pending = True
        with self.assertRaises(SegmentYield):
            journey.segment_gate()
        journey.state = {'root': 'battle'}
        journey.segment_gate()
        journey._note_segment_fight({'kind': 'caught', 'won': True, 'blackout': False}, None)
        self.assertTrue(journey._segment_yield_pending)
        journey._segment_yield_pending = False
        journey._segment_fights = 0
        journey._note_segment_fight({'kind': 'victory', 'won': True, 'blackout': False}, 'BUG CATCHER')
        self.assertTrue(journey._segment_yield_pending)
        journey._segment_yield_pending = False
        before = journey._segment_fights
        journey._note_segment_fight({'kind': 'loss', 'won': False, 'blackout': True}, 'BUG CATCHER')
        self.assertEqual(journey._segment_fights, before)
        self.assertFalse(journey._segment_yield_pending)

    def _run_acceptor(self):
        from tools.harness.brock_journey import BrockJourney
        journey = BrockJourney.__new__(BrockJourney)
        journey.config = {'segment': 'brock', 'segment_headroom': None}
        journey.summary = {'battles': []}
        journey._segment_fights = 0
        journey._segment_yield_pending = False
        journey.capture_escape = False
        journey.state = {}
        return journey

    def test_abra_teleport_is_an_enemy_left_run(self):
        journey = self._run_acceptor()
        journey.state = {
            'root': 'overworld',
            'last_battle_outcome': {
                'kind': 'run', 'won': False, 'blackout': False,
                'enemy_hp': 22, 'player_hp': 37, 'money_delta': 0, 'payout': 0,
            },
            'field_encounter': {'species': 'abra'},
        }
        self.assertEqual(
            journey._accept_battle_run('preparation-1', None, None, 6596, []),
            (False, False))
        row = journey.summary['battles'][-1]
        self.assertEqual(row['terminal'], {'kind': 'run', 'evidence': 'enemy left', 'species': 'abra'})
        self.assertIs(row['outcome']['won'], False)
        self.assertEqual(journey._segment_fights, 1)
        self.assertFalse(journey._segment_yield_pending)
        journey.state = {'root': 'dialog', 'last_battle_outcome': {'kind': 'run', 'won': False, 'blackout': False}}
        self.assertIsNone(journey._accept_battle_run('preparation-1', None, None, 6596, []))
        self.assertEqual(len(journey.summary['battles']), 1)
        journey.state = {'root': 'overworld', 'last_battle_outcome': {'kind': 'run', 'won': True, 'blackout': False}}
        self.assertIsNone(journey._accept_battle_run('preparation-1', None, None, 6596, []))
        journey.state = {'root': 'overworld', 'last_battle_outcome': {'kind': 'run', 'won': False, 'blackout': True}}
        self.assertIsNone(journey._accept_battle_run('preparation-1', None, None, 6596, []))
        journey.state = {'root': 'overworld'}
        self.assertIsNone(journey._accept_battle_run('preparation-1', None, None, 6596, []))
        self.assertEqual(journey._segment_fights, 1)

    def test_enemy_flee_counts_toward_the_cap_and_does_not_save_early(self):
        from tools.harness.brock_journey import SEGMENT_FIGHT_CAP
        journey = self._run_acceptor()
        journey.state = {
            'root': 'overworld',
            'last_battle_outcome': {'kind': 'run', 'won': False, 'blackout': False, 'enemy_hp': 18, 'player_hp': 37},
            'field_encounter': {'species': 'rattata'},
        }
        self.assertEqual(journey._accept_battle_run('preparation-2', None, None, 6596, []), (False, False))
        self.assertEqual(journey.summary['battles'][-1]['terminal']['evidence'], 'enemy left')
        self.assertEqual(journey.summary['battles'][-1]['terminal']['species'], 'rattata')
        self.assertFalse(journey._segment_yield_pending)
        for _ in range(SEGMENT_FIGHT_CAP - 2):
            journey._accept_battle_run('preparation-2', None, None, 6596, [])
            self.assertFalse(journey._segment_yield_pending)
        journey._accept_battle_run('preparation-2', None, None, 6596, [])
        self.assertEqual(journey._segment_fights, SEGMENT_FIGHT_CAP)
        self.assertTrue(journey._segment_yield_pending)

    def test_our_own_run_stays_the_capture_escape_record(self):
        journey = self._run_acceptor()
        journey.capture_escape = True
        journey.state = {
            'root': 'dialog',
            'last_battle_outcome': {'kind': 'run', 'won': False, 'blackout': False},
            'field_encounter': {'species': 'pidgey'},
        }
        choices = [{'move': 'run'}]
        self.assertEqual(journey._accept_battle_run('preparation-3', None, None, 6596, choices), (False, False))
        row = journey.summary['battles'][-1]
        self.assertEqual(row['terminal'], {'kind': 'run', 'evidence': 'actual RUN input returned from battle'})
        self.assertEqual(row['choices'], choices)
        self.assertNotIn('species', row['terminal'])
        self.assertEqual(journey._segment_fights, 1)
        self.assertFalse(journey._segment_yield_pending)

    def test_interruptions_are_not_passes_or_game_failures(self):
        from tools.harness.restarting import interruption_result, memory_budget_tripped
        limit = 9 * 1024 ** 3
        self.assertFalse(memory_budget_tripped(limit - 1))
        self.assertTrue(memory_budget_tripped(limit))
        self.assertFalse(memory_budget_tripped(None))
        for kind in ('MEMORY_BUDGET', 'SLICE_MEMORY', 'HOST_MEMORY', 'SEGMENT_BUDGET'):
            row = interruption_result(kind, 'session')
            self.assertIs(row['ok'], False)
            self.assertIs(row['game_failure'], False)
            self.assertEqual(row['error'], kind)
            self.assertEqual(row['interruption'], kind)
            self.assertNotIn('slice_current', row)
            self.assertNotIn('available_kib', row)
        stopped = interruption_result('SLICE_MEMORY', 'session', slice_current=1, slice_max=2)
        self.assertIs(stopped['game_failure'], False)
        self.assertEqual(stopped['slice_current'], 1)
        self.assertEqual(stopped['slice_max'], 2)
        host = interruption_result('HOST_MEMORY', 'session', available_kib=2 * 1024 * 1024 - 1)
        self.assertIs(host['game_failure'], False)
        self.assertEqual(host['available_kib'], 2 * 1024 * 1024 - 1)

    def test_continue_waits_out_the_intro_movie_before_loading_the_save(self):
        from tools.harness.brock_journey import BrockJourney

        class Client:
            def __init__(self):
                self.commands = []

            def send(self, commands, timeout=60, max_frames=1800):
                self.commands.extend(commands)

                def awaited(path, value):
                    return any(isinstance(item, dict) and item.get('op') == 'await'
                               and item.get('path') == path and item.get('equals') == value
                               for item in self.commands)

                phase = 'intro'
                root = 'title'
                if awaited('root', 'overworld'):
                    phase, root = 'closed', 'overworld'
                elif awaited('title.phase', 'continue-info'):
                    phase = 'continue-info'
                elif awaited('title.phase', 'menu'):
                    phase = 'menu'
                return {'snapshot': {
                    'root': root,
                    'title': {
                        'phase': phase,
                        'selected': 1,
                        'menu': {'options': ['CONTINUE', 'NEW GAME', 'OPTION'], 'active': phase == 'menu'},
                    },
                }}

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            client = Client()
            journey = BrockJourney(client, directory, {'name': 'brock-continue', 'segment': 'brock'})
            journey.present_title_menu()
            self.assertEqual(journey.state['title']['phase'], 'menu')
            journey.capture_presentation = lambda label, kind: None
            journey.confirm_saved_continue()
            self.assertEqual(journey.state['root'], 'overworld')
        strings = [item for item in client.commands if isinstance(item, str)]
        self.assertEqual(strings, [
            'wait 260', 'press a', 'wait 30', 'press a', 'wait 30',
            'press a', 'wait 45', 'press a',
        ])
        awaited = [item for item in client.commands if isinstance(item, dict)]
        self.assertEqual(
            [(item['path'], item['equals']) for item in awaited],
            [('title.phase', 'menu'), ('title.phase', 'continue-info'), ('root', 'overworld')],
        )

    def test_continue_accepts_the_info_page_when_the_intro_already_finished(self):
        from tools.harness.brock_journey import BrockJourney

        class Client:
            def __init__(self):
                self.commands = []

            def send(self, commands, timeout=60, max_frames=1800):
                self.commands.extend(commands)

                def awaited(path, value):
                    return any(isinstance(item, dict) and item.get('op') == 'await'
                               and item.get('path') == path and item.get('equals') == value
                               for item in self.commands)

                phase, root = 'continue-info', 'title'
                if awaited('root', 'overworld'):
                    phase, root = 'closed', 'overworld'
                return {'snapshot': {
                    'root': root,
                    'title': {
                        'phase': phase,
                        'selected': 1,
                        'menu': {'options': ['CONTINUE', 'NEW GAME', 'OPTION'], 'active': True},
                    },
                }}

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            client = Client()
            journey = BrockJourney(client, directory, {'name': 'brock-continue', 'segment': 'brock'})
            journey.present_title_menu()
            self.assertEqual(journey.state['title']['phase'], 'continue-info')
            journey.confirm_saved_continue()
            self.assertEqual(journey.state['root'], 'overworld')
        strings = [item for item in client.commands if isinstance(item, str)]
        self.assertEqual(strings, [
            'wait 260', 'press a', 'wait 30', 'press a', 'wait 45', 'press a',
        ])
        awaited = [item for item in client.commands if isinstance(item, dict)]
        self.assertEqual(
            [(item['path'], item['equals']) for item in awaited],
            [('root', 'overworld')],
        )

    def test_continue_presses_a_again_when_save_inspect_lands_on_the_title(self):
        from tools.harness.brock_journey import BrockJourney

        class Client:
            def __init__(self):
                self.commands = []

            def send(self, commands, timeout=60, max_frames=1800):
                self.commands.extend(commands)

                def awaited(path, value):
                    return any(isinstance(item, dict) and item.get('op') == 'await'
                               and item.get('path') == path and item.get('equals') == value
                               for item in self.commands)

                presses = sum(item == 'press a' for item in self.commands)
                phase, root = 'title', 'title'
                if awaited('root', 'overworld'):
                    phase, root = 'closed', 'overworld'
                elif awaited('title.phase', 'continue-info'):
                    phase = 'continue-info'
                elif presses >= 3 and awaited('title.phase', 'menu'):
                    phase = 'menu'
                return {'snapshot': {
                    'root': root,
                    'title': {
                        'phase': phase,
                        'selected': 1,
                        'menu': {'options': ['CONTINUE', 'NEW GAME', 'OPTION'], 'active': phase == 'menu'},
                    },
                }}

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            client = Client()
            journey = BrockJourney(client, directory, {'name': 'brock-continue', 'segment': 'brock'})
            journey.present_title_menu()
            self.assertEqual(journey.state['title']['phase'], 'menu')
            journey.capture_presentation = lambda label, kind: None
            journey.confirm_saved_continue()
            self.assertEqual(journey.state['root'], 'overworld')
        self.assertEqual(client.commands[:5], [
            'wait 260', 'press a', 'wait 30', 'press a', 'press a',
        ])
        strings = [item for item in client.commands if isinstance(item, str)]
        self.assertEqual(strings, [
            'wait 260', 'press a', 'wait 30', 'press a', 'press a', 'wait 30',
            'press a', 'wait 45', 'press a',
        ])
        awaited = [item for item in client.commands if isinstance(item, dict)]
        self.assertEqual(
            [(item['path'], item['equals']) for item in awaited],
            [('title.phase', 'menu'), ('title.phase', 'continue-info'), ('root', 'overworld')],
        )
        menu_at = next(index for index, item in enumerate(client.commands)
                       if isinstance(item, dict) and item.get('equals') == 'menu')
        self.assertEqual(sum(item == 'press a' for item in client.commands[:menu_at]), 3)

        class Preparing(Client):
            def send(self, commands, timeout=60, max_frames=1800):
                self.commands.extend(commands)

                def awaited(path, value):
                    return any(isinstance(item, dict) and item.get('op') == 'await'
                               and item.get('path') == path and item.get('equals') == value
                               for item in self.commands)

                phase = 'preparing' if not awaited('title.phase', 'title') else 'title'
                if awaited('title.phase', 'menu') and sum(item == 'press a' for item in self.commands) >= 3:
                    phase = 'menu'
                return {'snapshot': {
                    'root': 'title',
                    'title': {'phase': phase, 'selected': 1, 'menu': {'options': ['CONTINUE'], 'active': phase == 'menu'}},
                }}

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            preparing = Preparing()
            journey = BrockJourney(preparing, directory, {'name': 'brock-continue', 'segment': 'brock'})
            journey.present_title_menu()
            self.assertEqual(journey.state['title']['phase'], 'menu')
        title_at = next(index for index, item in enumerate(preparing.commands)
                        if isinstance(item, dict) and item.get('equals') == 'title')
        menu_at = next(index for index, item in enumerate(preparing.commands)
                       if isinstance(item, dict) and item.get('equals') == 'menu')
        self.assertLess(title_at, menu_at)
        self.assertEqual(preparing.commands[title_at + 1], 'press a')

    def test_blue_pose_policy_does_not_stop_the_cerulean_save(self):
        from unittest.mock import patch
        from tools.harness.brock_journey import BrockJourney
        from tools.harness.cerulean_journey import CeruleanJourney
        from tools.harness.protocol import ProtocolError
        message = (
            "unqualified source pose policy: SPRITE_BLUE stand down "
            "(protected greyhair/legacy-omitted) in pokered:CERULEAN_CITY:objects:1"
        )
        empty = "Brock world capture lacks visible source actors"
        nobody = "no actual source poses qualified in first-world PNG"
        clipped = "moving source actor is not sufficiently visible for exact pose proof"
        missing = "missing first-world source sprite: SPRITE_SILPH_WORKER_F"
        messages = []

        def parent(self, label, kind):
            raise ProtocolError(messages[-1])

        def qualify(build, png, state, kind):
            return {"kind": kind}

        def identify(client, state, label):
            return {"request_id": "shot"}

        with tempfile.TemporaryDirectory(dir="/var/tmp") as directory:
            journey = CeruleanJourney.for_segment(
                None, directory, {"name": "brock-continue", "segment": "brock"})
            with patch.object(BrockJourney, "capture_presentation", parent), \
                    patch("tools.harness.brock_capture.qualify", qualify), \
                    patch("tools.harness.brock_capture.identify", identify):
                messages.append(message)
                proof = journey.capture_presentation("brock-game-saved", "world")
                messages.append(empty)
                quiet = journey.capture_presentation("brock-game-saved-empty", "world")
                messages.append(nobody)
                bare = journey.capture_presentation("brock-game-saved-nobody", "world")
                messages.append(clipped)
                walker = journey.capture_presentation("brock-game-saved-walker", "world")
                messages.append(missing)
                gym = journey.capture_presentation("brock-game-saved-gym", "world")
            self.assertEqual(proof["kind"], "world-basic")
            self.assertEqual(proof["pose_unqualified"], message)
            self.assertEqual(quiet["kind"], "world-basic")
            self.assertEqual(quiet["world_proof"], empty)
            self.assertNotIn("pose_unqualified", quiet)
            self.assertEqual(bare["kind"], "world-basic")
            self.assertEqual(bare["world_proof"], nobody)
            self.assertNotIn("pose_unqualified", bare)
            self.assertEqual(walker["kind"], "world-basic")
            self.assertEqual(walker["world_proof"], clipped)
            self.assertNotIn("pose_unqualified", walker)
            self.assertEqual(gym["kind"], "world-basic")
            self.assertEqual(gym["world_proof"], missing)
            self.assertNotIn("pose_unqualified", gym)
            self.assertEqual(journey.summary["presentation_evidence"], [proof, quiet, bare, walker, gym])

            def mismatch(self, label, kind):
                raise ProtocolError("first-world PNG source pose mismatch: blue")

            with patch.object(BrockJourney, "capture_presentation", mismatch):
                with self.assertRaisesRegex(ProtocolError, "pose mismatch"):
                    journey.capture_presentation("brock-game-saved", "world")

    def test_easing_camera_matches_the_rounded_draw_offset(self):
        import tempfile
        from PIL import Image
        from tools.harness.motion_journey import rendered_camera_origin, verify_rendered_poses
        from tools.harness.protocol import ProtocolError
        from tools.tests.test_motion_source_render import SourcePoseTests
        from tools.visual.event_art import raster
        self.assertEqual(rendered_camera_origin({'x': 0, 'y': 464.58563232422}), (0, 465))
        self.assertEqual(rendered_camera_origin({'x': 0, 'y': 464}), (0, 464))
        self.assertEqual(rendered_camera_origin({'x': 16.5, 'y': -0.5}), (17, -1))
        with tempfile.TemporaryDirectory() as folder:
            root, png, state, strip = SourcePoseTests().stage(folder)
            sprite = raster(strip['frames'][str(strip['standing']['down'])])
            # Camera 16.585 draws one pixel above the integer-16 origin.
            image = Image.new('RGBA', (400, 240), 'white')
            image.alpha_composite(sprite, (160, 87))
            image.save(png)
            state['camera'] = {'x': 0, 'y': 16.58563232422}
            proof = verify_rendered_poses(root, png, state)['actors'][0]
            self.assertGreater(proof['opaque_pixels_checked'], 32)
            state['camera'] = {'x': 0, 'y': 16}
            with self.assertRaisesRegex(ProtocolError, 'source pose mismatch'):
                verify_rendered_poses(root, png, state)

    def test_durable_hashes_keep_the_save_and_ignore_handshake_checksums(self):
        # Boot may rewrite handshake files. It may not rewrite a save.
        # Ignored files, and no fields inside a save: the whole recent/ tree,
        # owner.lock, trace.jsonl, captures.jsonl, boot-trace.tsv, every
        # TRANSIENT name, that name plus .tmp, and that name plus .sha256.
        # The active slot is whichever of adventure.a.json and adventure.b.json
        # has the greater sequence. That field stays inside the hashed file.
        from tools.harness.restarting import TRANSIENT, durable_hashes
        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            data = Path(directory)
            slot_a = b'{"checksum":"aa","format":"pokemon-playdate-save","payload":"slot-a","schema":1,"sequence":"1"}'
            slot_b = b'{"checksum":"bb","format":"pokemon-playdate-save","payload":"slot-b","schema":1,"sequence":"2"}'
            candidate = b'{"checksum":"cc","format":"pokemon-playdate-save","payload":"candidate","schema":1,"sequence":"3"}'
            originals = {
                'adventure.a.json': slot_a,
                'adventure.b.json': slot_b,
                'adventure.candidate.json': candidate,
                'adventure.a.json.sha256': b'save-checksum\n',
            }
            for name, content in originals.items():
                (data / name).write_bytes(content)
            (data / 'recent').mkdir()
            (data / 'recent' / 'frame.png').write_bytes(b'png')
            for name in ('owner.lock', 'trace.jsonl', 'captures.jsonl', 'boot-trace.tsv'):
                (data / name).write_text('old\n')
            for name in TRANSIENT:
                (data / name).write_text('old\n')
                (data / (name + '.tmp')).write_text('old\n')
                (data / (name + '.sha256')).write_text('old\n')
            hashed = durable_hashes(data)
            self.assertEqual(set(hashed), set(originals))

            (data / 'recent' / 'frame.png').write_bytes(b'png2')
            for name in ('owner.lock', 'trace.jsonl', 'captures.jsonl', 'boot-trace.tsv'):
                (data / name).write_text('new\n')
            for name in TRANSIENT:
                (data / name).write_text('new\n')
                (data / (name + '.tmp')).write_text('new\n')
                (data / (name + '.sha256')).write_text('new\n')
            self.assertEqual(durable_hashes(data), hashed)

            def changed(name, content):
                path = data / name
                if content is None:
                    path.unlink()
                else:
                    path.write_bytes(content)
                try:
                    self.assertNotEqual(durable_hashes(data), hashed)
                finally:
                    if name in originals:
                        path.write_bytes(originals[name])
                    self.assertEqual(durable_hashes(data), hashed)

            changed('adventure.a.json', slot_a + b'\n')
            changed('adventure.b.json', slot_b + b'\n')
            changed('adventure.candidate.json', candidate + b'\n')
            changed('adventure.a.json.sha256', b'other-save-checksum\n')
            # sequence 0 makes slot A the newer published slot.
            changed('adventure.b.json', slot_b.replace(b'"sequence":"2"', b'"sequence":"0"'))
            changed('adventure.a.json', None)
            changed('adventure.b.json', None)
            changed('adventure.candidate.json', None)

    def test_heavy_lock_probe_sees_a_held_lock_and_a_free_one(self):
        import fcntl
        from tools.harness.restarting import heavy_lock_busy
        fd, path = tempfile.mkstemp(dir='/var/tmp')
        os.close(fd)
        try:
            self.assertFalse(heavy_lock_busy(path))
            held = os.open(path, os.O_RDWR)
            try:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertTrue(heavy_lock_busy(path))
                fcntl.flock(held, fcntl.LOCK_UN)
            finally:
                os.close(held)
            self.assertFalse(heavy_lock_busy(path))
        finally:
            os.unlink(path)

    def test_checkpoint_records_null_memory_when_no_simulator_sample_exists(self):
        class Client:
            def send(self, commands, timeout=60, max_frames=1800):
                return {'snapshot': {'root': 'overworld'}}

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            frames = Path(directory) / 'frames'
            frames.mkdir()
            (frames / 'sample.png').write_bytes(b'png')
            journey = ParcelJourney(Client(), directory, {'name': 'parcel-natural'})
            journey.state = {'root': 'overworld'}
            journey.checkpoint('sample')
            self.assertEqual(journey.checkpoints[-1]['memory_bytes'], None)
            text = (Path(directory) / 'checkpoint-memory.jsonl').read_text()
            self.assertIn('"memory_bytes": null', text)

    def test_preparation_and_each_trainer_save_in_separate_slices(self):
        from tools.harness.brock_journey import (
            BROCK, FOREST, FOREST_BY_PHASE, JR, LEGACY_SEGMENTS, MAPS, PHASE_NAMES, SLICE_ENDS,
            BrockJourney, SegmentYield,
        )
        from tools.harness.restarting import packet_keys_ok
        route = PHASE_NAMES.index('route2-capture')
        self.assertEqual(list(FOREST_BY_PHASE.values()), FOREST)
        self.assertEqual(PHASE_NAMES[route + 1], 'forest-approach')
        self.assertEqual(LEGACY_SEGMENTS['forest'], 'forest-approach')
        self.assertNotIn('forest', PHASE_NAMES)
        for name in ('route2-capture', 'forest-approach', 'forest-2', 'forest-3', 'forest-4', 'prepared', 'pewter-houses', 'gym-jr', 'brock', 'route3-2', 'misty', 'surge', 'erika', 'koga'):
            if name == 'koga':
                self.assertNotIn(name, SLICE_ENDS)
            else:
                self.assertIn(name, SLICE_ENDS)
        self.assertNotIn('parcel-received', SLICE_ENDS)
        self.assertEqual(PHASE_NAMES[PHASE_NAMES.index('brock') + 1], 'route3-2')
        self.assertEqual(PHASE_NAMES[-1], 'koga')
        self.assertEqual(PHASE_NAMES[PHASE_NAMES.index('misty') + 1], 'bill')
        self.assertEqual(PHASE_NAMES[PHASE_NAMES.index('surge') + 1], 'route9')
        base = {'schema': 1, 'kind': 'brock-saved', 'build_id': 'b', 'session_id': 's', 'state': {'zone_id': 'x'}}
        self.assertTrue(packet_keys_ok({**base, 'segment': 'route2-capture', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'forest'}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'forest-2'}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'misty', 'dev_sha256': 'ab' * 32}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'bill', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'surge', 'segment_complete': True}))
        self.assertFalse(packet_keys_ok({**base, 'segment': 'not-a-phase'}))
        self.assertFalse(packet_keys_ok({**base, 'dev_sha256': 'zz' * 32}))

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            journey = BrockJourney(FakeClient(), directory, {'name': 'brock-continue', 'segment': 'brock'})
            self.assertEqual(journey._resume_index({'segment': 'forest', 'segment_complete': False}), PHASE_NAMES.index('forest-approach'))
            self.assertEqual(journey._resume_index({'segment': 'route2-capture', 'segment_complete': False}), route)
            self.assertEqual(journey._resume_index({'segment': 'brock', 'segment_complete': True}), PHASE_NAMES.index('route3-2'))
            self.assertEqual(journey._resume_index({'segment': 'route3-2', 'segment_complete': False}), PHASE_NAMES.index('route3-2'))
            self.assertEqual(journey._resume_index({'segment': 'misty', 'segment_complete': True}), PHASE_NAMES.index('bill'))
            self.assertEqual(journey._resume_index({'segment': 'surge', 'segment_complete': True}), PHASE_NAMES.index('route9'))
            self.assertEqual(journey._resume_index({'segment': 'erika', 'segment_complete': True}), PHASE_NAMES.index('game-corner'))
            ran = []
            saved = {}
            journey._resume_at = 0
            journey._run_phase = ran.append
            journey._finish_slice = lambda segment, complete: saved.update(segment=segment, complete=complete)
            journey.segment_run(new_game=False, booted=True)
            self.assertEqual(ran, list(PHASE_NAMES[:route + 1]))
            self.assertEqual(saved, {'segment': 'forest-approach', 'complete': False})

            ran.clear()
            def yield_during_prep(name):
                ran.append(name)
                if name == 'route2-capture':
                    raise SegmentYield()
            journey._run_phase = yield_during_prep
            journey.segment_run(new_game=False, booted=True)
            self.assertEqual(saved['segment'], 'route2-capture')
            self.assertNotIn('forest-approach', ran)

            cursor = 'forest-approach'
            seen = []
            while cursor != 'brock':
                ran.clear()
                journey._resume_at = PHASE_NAMES.index(cursor)
                journey._run_phase = ran.append
                journey.segment_run(new_game=False, booted=True)
                self.assertEqual(ran, [cursor])
                self.assertIs(saved['complete'], False)
                seen.append(saved['segment'])
                cursor = saved['segment']
            self.assertEqual(seen, ['forest-2', 'forest-3', 'forest-4', 'prepared', 'pewter-houses', 'gym-jr', 'brock'])

            ran.clear()
            journey._resume_at = PHASE_NAMES.index('brock')
            journey._accept_witnesses = lambda: None
            journey.segment_run(new_game=False, booted=True)
            self.assertEqual(ran, ['brock'])
            self.assertEqual(saved, {'segment': 'route3-2', 'complete': False})

            journey.state = {'root': 'battle', 'overworld': 'explore'}
            with self.assertRaisesRegex(ProtocolError, 'menu save requires the field'):
                journey._require_menu_save_field()
            journey.state = {'root': 'overworld', 'overworld': 'explore'}
            journey._require_menu_save_field()

            calls = []
            beaten = set()
            journey.state = {'zone_id': MAPS['PewterCity'], 'root': 'overworld', 'overworld': 'explore'}
            journey.defeated = lambda trainer: trainer in beaten
            journey._buy_pewter_potions = lambda: calls.append('buy')
            def defeat(trainer):
                beaten.add(trainer)
                calls.append(('fight', trainer))
            journey.defeat_source = defeat
            journey.repeat_trainer = lambda trainer: calls.append(('repeat', trainer))
            journey.warp = lambda zone: calls.append(('warp', zone)) or journey.state.update(zone_id=zone)
            journey.center = lambda city: calls.append(('center', city))
            journey.flag = lambda name: True
            journey.quantity = lambda item: 1
            journey.checkpoint = lambda label: calls.append(('checkpoint', label))
            journey._phase_gym_jr()
            self.assertEqual(calls, [
                ('warp', MAPS['PewterGym']), ('fight', JR), ('repeat', JR),
                ('warp', MAPS['PewterCity']), ('center', MAPS['PewterCity']),
            ])
            self.assertNotIn('buy', calls)
            calls.clear()
            journey.state['zone_id'] = MAPS['PewterCity']
            journey._phase_brock()
            self.assertEqual(calls, [
                ('warp', MAPS['PewterGym']), ('fight', BROCK), ('repeat', BROCK),
                ('checkpoint', 'brock-badge-tm34'),
            ])

    def test_same_build_continue_accepts_a_new_session_and_refuses_a_different_build(self):
        from tools.harness.brock_journey import brock_resume_scenario, continuation_parent
        from tools.harness.restarting import install_resume_saves, packet_keys_ok, read_receipt, validate
        head = 'ae4e666c21b840b8af15ecee1ccd941ef6436af7'
        source = 'ba304b07e5f40e746bb749c31884d2f26c77ad3cc281cdcc0bc20c8264884332'
        build = head + ':' + source
        parent = 'dc1b655860474814a4869b6a14c6649f'
        child = 'newsession'
        pdx = 'c' * 64
        sdk = '3.1.2'
        other_head = ('ffff' * 10) + ':' + source
        other_source = head + ':' + ('ab' * 32)
        other_pdx = 'd' * 64
        packet = {
            'schema': 1, 'kind': 'brock-saved', 'build_id': build, 'session_id': parent,
            'state': {'zone_id': 'pokered:VIRIDIAN_FOREST'}, 'segment': 'prepared',
            'segment_complete': False,
            'witnesses': {'capture': True, 'preparation_switch': True, 'forest_potion': True},
            'lineage_head': head, 'source_sha256': source, 'pdx_sha256': pdx, 'sdk_version': sdk,
        }
        # A driver commit changes HEAD only. The game on the receipt is unchanged.
        child_identity = {
            'build_id': other_head, 'session_id': child,
            'source_sha256': source, 'pdx_sha256': pdx, 'sdk_version': sdk,
        }
        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            root = Path(directory)
            receipt = root / 'journey-receipt.json'
            receipt.write_text(json.dumps(packet))
            reference = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            self.assertEqual(read_receipt(reference, child_identity), packet)
            self.assertEqual(continuation_parent(packet, child_identity), parent)
            carried = dict(packet, session_id=child, parent_session_id=parent,
                           build_id=other_head, lineage_head='f' * 40)
            self.assertTrue(packet_keys_ok(carried))
            self.assertEqual(continuation_parent(carried, child_identity), parent)
            saves = root / 'saves'
            saves.mkdir()
            (saves / 'adventure.a.json').write_bytes(b'{"slot":"a"}\n')
            (saves / 'adventure.b.json').write_bytes(b'{"slot":"b"}\n')
            (saves / 'adventure.a.json.sha256').write_text('not-copied')
            resume = {'build_id': build, 'session_id': parent, 'receipt': reference, 'saves': str(saves)}
            data = root / 'data'
            data.mkdir()
            copied = install_resume_saves({'resume_from': resume}, child_identity, data, root)
            self.assertEqual(copied, reference)
            self.assertEqual((data / 'adventure.a.json').read_bytes(), b'{"slot":"a"}\n')
            self.assertEqual((data / 'adventure.b.json').read_bytes(), b'{"slot":"b"}\n')
            self.assertFalse((data / 'adventure.a.json.sha256').exists())
            self.assertEqual(child_identity['parent_session_id'], parent)

            receipt.write_text(json.dumps(dict(packet, build_id=other_source, source_sha256='ab' * 32)))
            changed = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(changed, child_identity)
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                continuation_parent(dict(packet, build_id=other_source, source_sha256='ab' * 32), child_identity)
            refused = root / 'data-source'
            refused.mkdir()
            with self.assertRaisesRegex(ProtocolError, 'resume build id does not match'):
                install_resume_saves(
                    {'resume_from': dict(resume, build_id=other_source, receipt=changed)},
                    child_identity, refused, root)
            self.assertEqual(list(refused.iterdir()), [])

            receipt.write_text(json.dumps(dict(packet, pdx_sha256=other_pdx)))
            changed = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(changed, child_identity)
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                continuation_parent(dict(packet, pdx_sha256=other_pdx), child_identity)
            refused = root / 'data-pdx'
            refused.mkdir()
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                install_resume_saves(
                    {'resume_from': dict(resume, receipt=changed)},
                    child_identity, refused, root)
            self.assertEqual(list(refused.iterdir()), [])

            receipt.write_text(json.dumps(dict(packet, sdk_version='9.9.9')))
            changed = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(changed, child_identity)
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                continuation_parent(dict(packet, sdk_version='9.9.9'), child_identity)

            cerulean = {'schema': 1, 'kind': 'cerulean-saved', 'build_id': other_head,
                        'session_id': parent, 'state': {'zone_id': 'pokered:CERULEAN_CITY'}}
            receipt.write_text(json.dumps(cerulean))
            cerulean_ref = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(cerulean_ref, child_identity)
            receipt.write_text(json.dumps(packet))
            reference = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            resume['receipt'] = reference
            scenario = brock_resume_scenario(2)
            scenario['resume_from'] = resume
            validate(scenario)
            with self.assertRaisesRegex(ProtocolError, 'prior saved journey receipt'):
                validate(brock_resume_scenario(2))

    def test_identity_stripped_pdx_ignores_stamps_and_an_old_receipt_follows_it(self):
        import struct
        import zlib
        from tools.harness.restarting import pdx_digest, read_receipt

        def pdz(entries):
            out = bytearray(b'Playdate PDZ\0\0\0\0')
            for name, body in entries:
                out += struct.pack('<I', 1)
                out += name.encode() + b'\0'
                while len(out) % 4:
                    out += b'\0'
                raw = body.encode()
                out += struct.pack('<I', len(raw))
                out += zlib.compress(raw)
            return bytes(out)

        def bundle(path, stamp, game):
            path.mkdir()
            (path / 'pdxinfo').write_text('bundleID=%s\n' % stamp)
            (path / 'main.pdz').write_bytes(pdz([
                ('dev/harness_build', stamp),
                ('main', game),
            ]))
            (path / 'note.txt').write_text('same')

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            root = Path(directory)
            left = root / 'left.pdx'
            right = root / 'right.pdx'
            bundle(left, 'session-a', 'GAME')
            bundle(right, 'session-b', 'GAME')
            self.assertEqual(pdx_digest(left), pdx_digest(right))
            changed = root / 'changed.pdx'
            bundle(changed, 'session-a', 'GAME2')
            self.assertNotEqual(pdx_digest(left), pdx_digest(changed))
            broken = root / 'broken.pdx'
            broken.mkdir()
            (broken / 'main.pdz').write_bytes(b'Playdate PDZ\0\0\0\0junk')
            with self.assertRaisesRegex(ProtocolError, 'unreadable'):
                pdx_digest(broken)

            source = 'ba' * 32
            head = 'ab' * 20
            other = 'cd' * 20
            sdk = '3.1.2'
            run = root / 'run'
            proc = run / 'processes' / '0005'
            proc.mkdir(parents=True)
            (run / 'build.json').write_text(json.dumps({
                'source_sha256': source, 'sdk_version': sdk, 'revision': head,
            }))
            saved = run / 'Harness.pdx'
            bundle(saved, 'old-session', 'GAME')
            digest = pdx_digest(saved)
            packet = {
                'schema': 1, 'kind': 'brock-saved',
                'build_id': head + ':' + source, 'session_id': 'oldsession',
                'state': {'zone_id': 'pokered:VIRIDIAN_FOREST'},
            }
            receipt = proc / 'journey-receipt.json'
            receipt.write_text(json.dumps(packet))
            reference = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            metadata = {
                'build_id': other + ':' + source,
                'session_id': 'newsession',
                'source_sha256': source,
                'sdk_version': sdk,
                'bundle': str(saved),
            }
            self.assertEqual(read_receipt(reference, metadata), packet)
            self.assertEqual(metadata['pdx_sha256'], digest)
            metadata.pop('pdx_sha256')
            metadata['bundle'] = str(changed)
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(reference, metadata)
            metadata['bundle'] = str(saved)
            metadata.pop('pdx_sha256', None)
            metadata['sdk_version'] = '9.9.9'
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(reference, metadata)
            metadata['sdk_version'] = sdk
            metadata.pop('pdx_sha256', None)
            metadata['source_sha256'] = 'ff' * 32
            metadata['build_id'] = other + ':' + ('ff' * 32)
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(reference, metadata)

    def test_brock_segment_continue_uses_the_brock_receipt(self):
        from tools.harness.brock_journey import BrockJourney
        from tools.harness.cerulean_journey import CeruleanJourney
        journey = CeruleanJourney.__new__(CeruleanJourney)
        journey.config = {'name': 'brock-continue', 'segment': 'brock'}
        seen = {}

        def fake(self, prior):
            seen['kind'] = prior.get('kind')
            return 'brock-route'

        original = BrockJourney.continue_saved
        BrockJourney.continue_saved = fake
        try:
            self.assertEqual(journey.continue_saved({'schema': 1, 'kind': 'brock-saved'}), 'brock-route')
        finally:
            BrockJourney.continue_saved = original
        self.assertEqual(seen['kind'], 'brock-saved')
        journey.config = {'name': 'cerulean-continue'}
        journey.client = type('Client', (), {'identity': {'build_id': 'head:source', 'session_id': 'session'}})()
        with self.assertRaisesRegex(ProtocolError, 'Cerulean continuation'):
            journey.continue_saved({'schema': 1, 'kind': 'brock-saved', 'build_id': 'other', 'session_id': 'nope'})

    def test_shipped_identity_accepts_dev_only_and_refuses_a_game_byte(self):
        import struct
        import zlib
        from tools.harness.brock_journey import continuation_parent
        from tools.harness.restarting import (
            dev_source_digest, install_resume_saves, pdx_digest, read_receipt, saved_shipped_game,
            shipped_source_digest,
        )

        def pdz(entries):
            out = bytearray(b'Playdate PDZ\0\0\0\0')
            for name, body in entries:
                out += struct.pack('<I', 1)
                out += name.encode() + b'\0'
                while len(out) % 4:
                    out += b'\0'
                raw = body if isinstance(body, bytes) else body.encode()
                out += struct.pack('<I', len(raw))
                out += zlib.compress(raw)
            return bytes(out)

        def write_tree(root, game, dev):
            source = root / 'Source'
            (source / 'dev').mkdir(parents=True)
            (source / 'pdxinfo').write_text('name=Test\nbundleID=com.example.game\n')
            (source / 'main.lua').write_text(game)
            (source / 'dev' / 'harness.lua').write_text(dev)
            bundle = root / 'Harness.pdx'
            bundle.mkdir()
            (bundle / 'pdxinfo').write_text('bundleID=session\n')
            (bundle / 'main.pdz').write_bytes(pdz([
                ('dev/harness_build', 'stamp'),
                ('dev/harness', dev),
                ('main', game),
            ]))
            (bundle / 'dev' / 'note.txt').parent.mkdir()
            (bundle / 'dev' / 'note.txt').write_text(dev)

        full = 'aa' * 32
        other_full = 'bb' * 32
        head = 'ab' * 20
        new_head = 'cd' * 20
        sdk = '3.1.2'
        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            root = Path(directory)
            producer = root / 'producer'
            write_tree(producer, 'GAME', 'dev-old')
            project = root / 'project'
            write_tree(project, 'GAME', 'dev-new')
            legacy_pdx = pdx_digest(producer / 'Harness.pdx')
            shipped_pdx = pdx_digest(producer / 'Harness.pdx', shipped=True)
            self.assertEqual(shipped_pdx, pdx_digest(project / 'Harness.pdx', shipped=True))
            self.assertNotEqual(legacy_pdx, pdx_digest(project / 'Harness.pdx'))
            shipped_source = shipped_source_digest(producer / 'Source')
            self.assertEqual(shipped_source, shipped_source_digest(project / 'Source'))
            self.assertNotEqual(dev_source_digest(producer / 'Source'), dev_source_digest(project / 'Source'))
            (producer / 'build.json').write_text(json.dumps({
                'source_sha256': full, 'sdk_version': sdk, 'original_pdxinfo': (producer / 'Source' / 'pdxinfo').read_text(),
            }))
            proc = producer / 'processes' / '0001'
            proc.mkdir(parents=True)
            packet = {
                'schema': 1, 'kind': 'brock-saved', 'build_id': head + ':' + full, 'session_id': 'oldsession',
                'state': {'zone_id': 'pokered:PEWTER_GYM'}, 'segment': 'brock', 'segment_complete': True,
                'source_sha256': full, 'pdx_sha256': legacy_pdx, 'sdk_version': sdk,
            }
            receipt = proc / 'journey-receipt.json'
            receipt.write_text(json.dumps(packet))
            reference = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            metadata = {
                'build_id': new_head + ':' + other_full, 'session_id': 'newsession',
                'source_sha256': other_full, 'sdk_version': sdk,
                'bundle': str(project / 'Harness.pdx'), 'project': str(project),
            }
            self.assertEqual(read_receipt(reference, metadata), packet)
            self.assertEqual(saved_shipped_game(packet, receipt)['source_sha256'], shipped_source)
            self.assertEqual(saved_shipped_game(packet, receipt)['pdx_sha256'], shipped_pdx)
            identity = dict(metadata, shipped_game=saved_shipped_game(packet, receipt))
            self.assertEqual(continuation_parent(packet, identity, str(receipt)), 'oldsession')
            # dev_sha256 is recorded and is not what the compare uses.
            stamped = dict(packet, dev_sha256='cd' * 32, source_sha256=shipped_source, pdx_sha256=shipped_pdx)
            receipt.write_text(json.dumps(stamped))
            reference = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            self.assertEqual(read_receipt(reference, metadata)['dev_sha256'], 'cd' * 32)
            swapped = dict(stamped, dev_sha256='ef' * 32)
            receipt.write_text(json.dumps(swapped))
            reference = {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
            self.assertEqual(read_receipt(reference, metadata)['dev_sha256'], 'ef' * 32)

            (project / 'Source' / 'main.lua').write_text('GAME-CHANGED')
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(reference, metadata)
            (project / 'Source' / 'main.lua').write_text('GAME')
            (project / 'Harness.pdx' / 'main.pdz').write_bytes(pdz([
                ('dev/harness', 'dev-new'),
                ('main', 'GAME-CHANGED'),
            ]))
            with self.assertRaisesRegex(ProtocolError, 'wrong-build'):
                read_receipt(reference, metadata)

            bare = root / 'bare-receipt.json'
            bare.write_text(json.dumps(packet))
            bare_ref = {'path': str(bare), 'sha256': hashlib.sha256(bare.read_bytes()).hexdigest()}
            saves = root / 'saves'
            saves.mkdir()
            (saves / 'adventure.a.json').write_bytes(b'{}\n')
            refused = root / 'data'
            refused.mkdir()
            with self.assertRaisesRegex(ProtocolError, 'resume build id does not match this process'):
                install_resume_saves(
                    {'resume_from': {
                        'build_id': head + ':' + full, 'session_id': 'oldsession',
                        'receipt': bare_ref, 'saves': str(saves),
                    }},
                    metadata, refused, root)
            self.assertEqual(list(refused.iterdir()), [])

    def test_missing_container_sample_waits_through_create_and_one_boot_retry(self):
        from tools.harness.restarting import CONTAINER_BOOT_GRACE, boot_retry_allowed, sample_miss_counts
        self.assertFalse(sample_miss_counts(None, False, 1))
        self.assertFalse(sample_miss_counts(None, False, CONTAINER_BOOT_GRACE - 0.1))
        self.assertTrue(sample_miss_counts(None, False, CONTAINER_BOOT_GRACE))
        self.assertTrue(sample_miss_counts(None, True, 0))
        self.assertFalse(sample_miss_counts(100, True, 0))
        self.assertTrue(boot_retry_allowed('simulator memory unsamplable', False, False, False, 1, True))
        self.assertFalse(boot_retry_allowed('simulator memory unsamplable', False, False, False, 2, True))
        self.assertFalse(boot_retry_allowed('simulator memory unsamplable', True, False, False, 1, True))
        self.assertFalse(boot_retry_allowed('simulator memory unsamplable', False, True, False, 1, True))
        self.assertFalse(boot_retry_allowed('simulator memory unsamplable', False, False, True, 1, True))
        self.assertFalse(boot_retry_allowed('MEMORY_BUDGET', False, False, False, 1, True))
        self.assertFalse(boot_retry_allowed('simulator memory unsamplable', False, False, False, 1, False))

    def test_an_unexpected_simulator_exit_retries_once_from_the_same_save(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.harness.protocol import OwnerLock, ProtocolError
        from tools.harness import restarting

        self.assertEqual(restarting.unexpected_exit_action(1, False, True, 0, None), 'retry')
        self.assertEqual(restarting.unexpected_exit_action(1, False, True, 1, None), 'stop')
        self.assertIsNone(restarting.unexpected_exit_action(1, True, True, 0, None))
        self.assertIsNone(restarting.unexpected_exit_action(1, False, False, 0, None))
        self.assertIsNone(restarting.unexpected_exit_action(1, False, True, 0, 'MEMORY_BUDGET'))
        self.assertIsNone(restarting.unexpected_exit_action(1, False, True, 0, 'SLICE_MEMORY'))
        self.assertIsNone(restarting.unexpected_exit_action(1, False, True, 0, 'HOST_MEMORY'))
        self.assertIsNone(restarting.unexpected_exit_action(137, False, True, 0, None))
        self.assertIsNone(restarting.unexpected_exit_action(4, False, True, 0, None))
        self.assertIsNone(restarting.unexpected_exit_action(-15, False, True, 0, None))
        self.assertIsNone(restarting.unexpected_exit_action(None, False, True, 0, None))

        class Proc:
            def __init__(self, pid):
                self.pid = pid
                self.returncode = None

            def poll(self):
                return self.returncode

        procs = []

        def popen(*args, **kwargs):
            proc = Proc(100 + len(procs))
            procs.append(proc)
            return proc

        def send(self, commands, timeout=60, max_frames=1800):
            procs[-1].returncode = 1
            raise ProtocolError('command timed out; cancellation unconfirmed; terminate owned runtime')

        class DummyGuard:
            def __init__(self, process, output, slice_dir=None, headroom_bytes=None):
                self.error = None
                self.budget = None
                self.peak_bytes = 0
                self.simulator_bytes = None
                self.slice_current = None
                self.slice_max = None
                self.samples = []
                self.headroom_bytes = headroom_bytes

            def close(self):
                pass

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            root = Path(directory)
            output, data = root / 'run', root / 'data'
            output.mkdir()
            data.mkdir()
            owner = OwnerLock(data / 'owner.lock')
            owner.__enter__()
            self.addCleanup(owner.__exit__, None, None, None)
            args = SimpleNamespace(ready_timeout=1, timeout=1, max_frames=30)
            metadata = {
                'build_id': 'build', 'session_id': 'session',
                'simulator': 'simulator', 'bundle': 'bundle',
            }
            scenario = {'processes': [{'requests': [['snapshot']]}, {'requests': [['snapshot']]}]}
            runner = SimpleNamespace(
                simulator_preflight=lambda: None,
                verify_request_outputs=lambda *a: None,
                finalize_captures=lambda *a: None,
                qualify_catalog=lambda *a: None,
                qualify_field_items=lambda *a: None,
                verify_png=lambda *a: None,
            )
            with patch.object(restarting.subprocess, 'Popen', popen), \
                 patch.object(restarting, 'wait_ready', return_value={'tick': 1}), \
                 patch.object(restarting, 'wait_for_simulator_turn', lambda output: None), \
                 patch.object(restarting, 'simulator_container_busy', lambda: False), \
                 patch.object(restarting, 'heavy_lock_busy', lambda path=None: False), \
                 patch.object(restarting, 'LinuxResidentGuard', DummyGuard), \
                 patch.object(restarting.time, 'sleep', lambda *a, **k: None), \
                 patch.object(restarting.shutil, 'disk_usage', return_value=SimpleNamespace(free=40 * 1024 ** 3)), \
                 patch.object(restarting.JourneyClient, 'send', send), \
                 patch('tools.harness.sim_container.read_slice_memory', return_value=(17 * 1024 ** 3, 11 * 1024 ** 3)), \
                 patch('tools.harness.sim_container.read_available_kib', return_value=20 * 1024 * 1024):
                code = restarting.run(args, scenario, metadata, output, data, owner, runner)
            self.assertEqual(code, 2)
            self.assertEqual(len(procs), 2)
            outcome = json.loads((output / 'outcome.json').read_text())
            self.assertFalse(outcome['game_failure'])
            self.assertEqual(outcome['error'], 'simulator exited unexpectedly')
            self.assertEqual(outcome['returncode'], 1)
            self.assertIn('before a game error', outcome['reason'])
            record = json.loads((output / 'processes' / '0001' / 'process.json').read_text())
            self.assertEqual(len(record['unexpected_exits']), 2)
            self.assertEqual(record['launches'][0]['slice_headroom'], 6 * 1024 ** 3)
            self.assertEqual(record['launches'][0]['available_kib'], 20 * 1024 * 1024)
            self.assertEqual(record['launches'][0]['required_kib'], 6 * 1024 * 1024)
            self.assertTrue((output / 'processes' / '0001' / 'simulator-attempt-1.log').is_file())
            self.assertFalse((output / 'processes' / '0002').exists())
            self.assertEqual(record['durable_before'], record.get('durable_before'))

    def test_loaded_pewter_house_opens_its_overlay_door_and_the_museum_stays_shut(self):
        from tools.harness.brock_journey import MAPS
        from tools.harness.early_house_journey import attach_house_models
        from tools.harness.parcel_journey import parcel_bundle_source
        from tools.harness.protocol import ProtocolError
        from tools.tests.test_brock_warp_reentry import WarpReentryTests
        host = WarpReentryTests('test_actual_recovery_arrival_requires_a_real_step_before_return')
        journey, visits = host.fixture()
        journey.build_evidence = parcel_bundle_source()
        attach_house_models(journey)
        city = journey.models[MAPS['PewterCity']]
        self.assertEqual(city.collision[13][29], 1)
        self.assertIn((29, 13), city.overlay_blocked)
        self.assertEqual(city.collision[29][7], 1)
        self.assertIn((7, 29), city.overlay_blocked)
        self.assertEqual(city.collision[7][14], 1)
        self.assertIn((14, 7), city.overlay_blocked)
        journey.state = {'zone_id': MAPS['PewterCity'], 'player': {'x': 29, 'y': 14, 'facing': 'up'}, 'npcs': []}
        with self.assertRaisesRegex(ProtocolError, 'no supported source warp'):
            journey.warp('pokered:MUSEUM_1F')
        self.assertEqual(city.collision[7][14], 1)
        self.assertEqual(city.collision[13][29], 1)
        journey.warp('pokered:PEWTER_NIDORAN_HOUSE')
        self.assertEqual(city.collision[13][29], 0)
        self.assertEqual(journey.state['zone_id'], 'pokered:PEWTER_NIDORAN_HOUSE')
        self.assertEqual(journey.position(), (4, 7))
        self.assertEqual(visits[-1][0], (29, 13))
        self.assertEqual(city.collision[7][14], 1)

    def _route_models(self):
        from tools.harness.brock_journey import MAPS, SourceGeometry
        root = Path(__file__).resolve().parents[2] / 'Source' / 'data' / 'pewterSlice'
        compact = json.loads((root / 'compact.json').read_text())
        doors = json.loads((root / 'doors.json').read_text())['tilesets']
        trainers = json.loads((root / 'trainers.json').read_text())['trainers']
        models = {}
        for name in ('Route2', 'ViridianForest', 'ViridianForestSouthGate', 'ViridianForestNorthGate', 'PewterCity'):
            data = json.loads((root / (name + '.json')).read_text())
            models[data['id']] = SourceGeometry.imported(data, compact['maps'][name])
        return models, doors, trainers

    def test_route2_south_plans_through_the_forest_gates_to_pewter(self):
        from tools.harness.brock_journey import FOREST, MAPS, plan_cross_map, project_slice_edge
        models, doors, trainers = self._route_models()
        plan = plan_cross_map(
            models, MAPS['Route2'], (8, 49), MAPS['PewterCity'],
            trainers=trainers, defeated=FOREST, doors=doors)
        self.assertEqual([leg['to_zone'] for leg in plan], [
            MAPS['ViridianForestSouthGate'], MAPS['ViridianForest'],
            MAPS['ViridianForestNorthGate'], MAPS['Route2'], MAPS['PewterCity'],
        ])
        self.assertEqual([leg['kind'] for leg in plan], ['warp', 'warp', 'warp', 'warp', 'cross'])
        route = models[MAPS['Route2']]
        south = { (event['x'], event['y']) for event in route.events['warps']
                  if event['destination'].get('map') == 'VIRIDIAN_FOREST_SOUTH_GATE' }
        north = { (event['x'], event['y']) for event in route.events['warps']
                  if event['destination'].get('map') == 'VIRIDIAN_FOREST_NORTH_GATE' }
        self.assertIn(plan[0]['tile'], south)
        self.assertTrue(plan[3]['arrival'] in north or (plan[3]['arrival'][0], plan[3]['arrival'][1] - 1) in north)
        self.assertEqual(plan[-1]['direction'], 'up')
        self.assertEqual(plan[-1]['tile'][1], 0)
        self.assertEqual(
            project_slice_edge(models, plan[-1]['from_zone'], plan[-1]['tile'], 'up'),
            (MAPS['PewterCity'], plan[-1]['arrival']))

    def test_missing_forest_leg_names_the_gate_it_cannot_leave(self):
        from tools.harness.brock_journey import FOREST, MAPS, plan_cross_map
        models, doors, trainers = self._route_models()
        gate = models[MAPS['ViridianForestSouthGate']]
        for event in gate.events['warps']:
            if event['destination'].get('map') == 'VIRIDIAN_FOREST':
                event['destination'] = dict(event['destination'], map='MISSING_FOREST_LEG')
        with self.assertRaises(ProtocolError) as caught:
            plan_cross_map(
                models, MAPS['Route2'], (8, 49), MAPS['PewterCity'],
                trainers=trainers, defeated=FOREST, doors=doors)
        message = str(caught.exception)
        self.assertIn('missing leg', message)
        self.assertIn(MAPS['ViridianForestSouthGate'], message)
        self.assertIn(MAPS['PewterCity'], message)
        self.assertNotRegex(message, r'reached \[[^\]]*pokered:VIRIDIAN_FOREST[,\]]')
        self.assertNotIn('no source-valid Brock path', message)

    def test_planned_yield_waits_for_simulator_shutdown_before_sigkill(self):
        from tools.harness import restarting
        from tools.harness.protocol import OwnerLock
        from tools.harness.run import SIMULATOR_SHUTDOWN_SECONDS
        data = Path(tempfile.mkdtemp())

        class Exits:
            def __init__(self):
                self.events = []
                self.waits = []
                self.returncode = None
            def poll(self):
                return self.returncode
            def terminate(self):
                self.events.append('terminate')
            def kill(self):
                self.events.append('kill')
            def wait(self, timeout):
                self.waits.append(timeout)
                self.returncode = -15
                return -15

        with OwnerLock(data / 'owner.lock') as owner:
            process = Exits()
            code = restarting.stop_owned(process, owner, data)
        self.assertEqual(code, -15)
        self.assertEqual(process.events, ['terminate'])
        self.assertEqual(process.waits, [SIMULATOR_SHUTDOWN_SECONDS])
        self.assertGreaterEqual(SIMULATOR_SHUTDOWN_SECONDS, 65)

    def test_shutdown_timeout_kills_only_after_that_wait(self):
        import subprocess
        from tools.harness import restarting
        from tools.harness.protocol import OwnerLock
        from tools.harness.run import SIMULATOR_SHUTDOWN_SECONDS
        data = Path(tempfile.mkdtemp())

        class Stuck:
            def __init__(self):
                self.events = []
                self.waits = []
            def poll(self):
                return None
            def terminate(self):
                self.events.append('terminate')
            def kill(self):
                self.events.append('kill')
            def wait(self, timeout):
                self.waits.append(timeout)
                raise subprocess.TimeoutExpired('owned', timeout)

        with OwnerLock(data / 'owner.lock') as owner:
            process = Stuck()
            with self.assertRaises(restarting.UnconfirmedExit):
                restarting.stop_owned(process, owner, data)
        self.assertEqual(process.events, ['terminate', 'kill'])
        self.assertEqual(process.waits, [SIMULATOR_SHUTDOWN_SECONDS, 3])

    def test_pewter_center_saves_after_the_heal_and_before_the_houses(self):
        from unittest.mock import patch
        from tools.harness.brock_journey import MAPS, BrockJourney, SegmentYield
        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            journey = BrockJourney(FakeClient(), directory, {'name': 'brock-continue', 'segment': 'brock'})
            calls = []
            journey.follow_route = lambda zone, goals=None: calls.append(('follow', zone)) or journey.state.update(zone_id=zone)
            journey._heal_at = lambda city, leave: calls.append(('heal', city, leave)) or journey.state.update(zone_id=MAPS['PewterPokecenter'])
            journey.state = {'zone_id': MAPS['Route2'], 'root': 'overworld', 'overworld': 'explore'}
            with patch('tools.harness.brock_journey.visit_early_houses', side_effect=AssertionError('houses before the center save')):
                with self.assertRaises(SegmentYield):
                    journey._phase_pewter_houses()
            self.assertEqual(calls, [
                ('follow', MAPS['PewterCity']),
                ('heal', MAPS['PewterCity'], False),
            ])
            self.assertEqual(journey.state['zone_id'], MAPS['PewterPokecenter'])

            calls.clear()
            journey.warp = lambda zone: calls.append(('warp', zone)) or journey.state.update(zone_id=zone)
            journey._buy_pewter_potions = lambda: calls.append('buy')
            journey.state['zone_id'] = MAPS['PewterPokecenter']
            with patch('tools.harness.brock_journey.visit_early_houses', side_effect=lambda journey, city: calls.append(('houses', city))):
                journey._phase_pewter_houses()
            self.assertEqual(calls, [
                ('warp', MAPS['PewterCity']),
                ('houses', MAPS['PewterCity']),
                'buy',
            ])

    def test_slice_stop_wakes_the_blocked_step_with_the_same_interruption(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.harness.protocol import Client, OwnerLock, ProtocolError
        from tools.harness import restarting

        guard = SimpleNamespace(budget=None, error=None)
        watch = restarting.MemoryStopWatch(guard)
        polls = {'n': 0}
        real_check = watch.check

        def check(command_deadline=None):
            polls['n'] += 1
            if polls['n'] >= 2:
                guard.budget = 'SLICE_MEMORY'
                guard.error = 'SLICE_MEMORY'
            real_check(command_deadline)

        watch.check = check
        data = Path(tempfile.mkdtemp())
        evidence = data / 'evidence'
        evidence.mkdir()
        started = time.monotonic()
        with OwnerLock(data / 'owner.lock') as owner:
            client = Client(data, 'build', 'session', evidence, owner=owner)
            client.history = watch
            with self.assertRaisesRegex(ProtocolError, '^SLICE_MEMORY$'):
                client.send(['wait 1'], timeout=30)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 2)
        self.assertGreaterEqual(polls['n'], 2)

        class Proc:
            def __init__(self):
                self.pid = 4242
                self.returncode = None
            def poll(self):
                return self.returncode
            def terminate(self):
                self.returncode = -15
            def kill(self):
                self.returncode = -9
            def wait(self, timeout=None):
                return self.returncode

        def popen(*args, **kwargs):
            return Proc()

        def send(self, commands, timeout=60, max_frames=1800):
            self.client.history.guard.budget = 'SLICE_MEMORY'
            self.client.history.guard.error = 'SLICE_MEMORY'
            self.client.history.guard.peak_bytes = 100
            self.client.history.guard.slice_current = 16
            self.client.history.guard.slice_max = 17
            self.client.history.guard.available_kib = 8000000
            self.client.history.guard.simulator_bytes = 100
            self.client.history.check()

        class DummyGuard:
            def __init__(self, process, output, slice_dir=None, headroom_bytes=None):
                self.error = None
                self.budget = None
                self.peak_bytes = 0
                self.simulator_bytes = None
                self.slice_current = None
                self.slice_max = None
                self.available_kib = None
                self.samples = []
                self.headroom_bytes = headroom_bytes
            def close(self):
                pass

        with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
            root = Path(directory)
            output, private = root / 'run', root / 'data'
            output.mkdir()
            private.mkdir()
            owner = OwnerLock(private / 'owner.lock')
            owner.__enter__()
            self.addCleanup(owner.__exit__, None, None, None)
            args = SimpleNamespace(ready_timeout=1, timeout=180, max_frames=30)
            metadata = {
                'build_id': 'build', 'session_id': 'session',
                'simulator': 'simulator', 'bundle': 'bundle',
            }
            scenario = {'processes': [{'requests': [['snapshot']]}, {'requests': [['snapshot']]}]}
            runner = SimpleNamespace(
                simulator_preflight=lambda: None,
                verify_request_outputs=lambda *a: None,
                finalize_captures=lambda *a: None,
                qualify_catalog=lambda *a: None,
                qualify_field_items=lambda *a: None,
                verify_png=lambda *a: None,
            )
            begun = time.monotonic()
            with patch.object(restarting.subprocess, 'Popen', popen), \
                 patch.object(restarting, 'wait_ready', return_value={'tick': 1}), \
                 patch.object(restarting, 'wait_for_simulator_turn', lambda output: None), \
                 patch.object(restarting, 'simulator_container_busy', lambda: False), \
                 patch.object(restarting, 'heavy_lock_busy', lambda path=None: False), \
                 patch.object(restarting, 'LinuxResidentGuard', DummyGuard), \
                 patch.object(restarting.time, 'sleep', lambda *a, **k: None), \
                 patch.object(restarting.shutil, 'disk_usage', return_value=SimpleNamespace(free=40 * 1024 ** 3)), \
                 patch.object(restarting.JourneyClient, 'send', send), \
                 patch('tools.harness.sim_container.read_slice_memory', return_value=(17 * 1024 ** 3, 11 * 1024 ** 3)), \
                 patch('tools.harness.sim_container.read_available_kib', return_value=20 * 1024 * 1024):
                code = restarting.run(args, scenario, metadata, output, private, owner, runner)
            self.assertLess(time.monotonic() - begun, 5)
            self.assertEqual(code, 2)
            outcome = json.loads((output / 'outcome.json').read_text())
            self.assertEqual(outcome['interruption'], 'SLICE_MEMORY')
            self.assertFalse(outcome['game_failure'])
            self.assertEqual(outcome['error'], 'SLICE_MEMORY')
            self.assertEqual(outcome['session_id'], 'session')
            self.assertEqual(outcome['memory_bytes'], 100)
            self.assertEqual(outcome['slice_current'], 16)
            self.assertEqual(outcome['slice_max'], 17)

    def test_talked_to_trainer_keeps_the_facing_toward_the_player(self):
        import shutil
        from PIL import Image
        from tools.harness.motion_journey import shade_raster, verify_rendered_poses
        repo = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = json.loads((repo / 'Source/data/sourceMaps.json').read_text())
            entry = manifest['maps']['PewterGym']
            paths = ['data/sourceMaps.json', entry['path'], 'data/pewterSlice/sprites.json']
            hashes = {}
            for relative in paths:
                target = root / 'Source' / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(repo / 'Source' / relative, target)
                hashes[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
            (root / 'source-manifest.json').write_text(json.dumps(hashes))
            definition = json.loads((root / 'Source' / entry['path']).read_text())
            event = next(item for item in definition['events']['objects'] if item['id'].endswith(':objects:1'))
            sprites = json.loads((root / 'Source' / 'data/pewterSlice/sprites.json').read_text())
            strip = sprites['sprites'][sprites['mapping'][event['sprite']]['name']]
            frame = strip['standing']['down']
            state = {
                'zone_id': entry['id'], 'zone': entry['key'], 'camera': {'x': 0, 'y': 0},
                'npcs': [{
                    'source_event_id': event['id'], 'pixel_x': 160, 'pixel_y': 24,
                    'facing': 'down', 'interacted': True,
                    'motion': {'phase': 'static', 'tick': 0},
                }],
            }
            png = root / 'world.png'
            sprite = shade_raster(strip['frames'][str(frame)])
            image = Image.new('RGBA', (400, 240), 'white')
            image.alpha_composite(sprite, (160, 24))
            image.save(png)
            proof = verify_rendered_poses(root, png, state)['actors'][0]
            self.assertEqual(proof['source_frame'], frame)
            self.assertEqual(proof['pose'], 'stand')
            self.assertFalse(proof['flip_x'])
            self.assertEqual(proof['dither'], 'shade-phase-0')
            self.assertGreater(proof['opaque_pixels_checked'], 32)
            turned = shade_raster(strip['frames'][str(strip['standing']['up'])])
            other = Image.new('RGBA', (400, 240), 'white')
            other.alpha_composite(turned, (160, 24))
            other.save(png)
            with self.assertRaisesRegex(ProtocolError, 'source pose mismatch'):
                verify_rendered_poses(root, png, state)
            state['npcs'][0]['interacted'] = False
            image.save(png)
            with self.assertRaisesRegex(ProtocolError, 'source pose mismatch'):
                verify_rendered_poses(root, png, state)

    def _stage_pose(self, root, relatives):
        import shutil
        repo = Path(__file__).resolve().parents[2]
        hashes = {}
        for relative in relatives:
            target = root / 'Source' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(repo / 'Source' / relative, target)
            hashes[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
        (root / 'source-manifest.json').write_text(json.dumps(hashes))
        return repo

    def test_untalked_route3_youngster_uses_the_content_owner_shade(self):
        from PIL import Image
        from tools.harness.motion_journey import shade_raster, verify_rendered_poses
        from tools.visual.event_art import raster
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            repo = Path(__file__).resolve().parents[2]
            manifest = json.loads((repo / 'Source/data/sourceMaps.json').read_text())
            entry = manifest['maps']['Route3']
            relatives = [
                'data/sourceMaps.json', entry['path'], 'data/sourceSlice/sprites.json',
                'data/vermilionPreparation/packages.json',
            ]
            self._stage_pose(root, relatives)
            definition = json.loads((root / 'Source' / entry['path']).read_text())
            event = next(item for item in definition['events']['objects'] if item['id'].endswith(':objects:3'))
            self.assertEqual(event['sprite'], 'SPRITE_YOUNGSTER')
            sprites = json.loads((root / 'Source/data/sourceSlice/sprites.json').read_text())
            strip = sprites['sprites'][event['sprite']]
            frame = strip['standing']['down']
            state = {
                'zone_id': entry['id'], 'zone': entry['key'], 'camera': {'x': 0, 'y': 0},
                'npcs': [{
                    'source_event_id': event['id'], 'pixel_x': 160, 'pixel_y': 24,
                    'facing': 'down', 'interacted': False,
                    'motion': {'phase': 'static', 'tick': 0},
                }],
            }
            png = root / 'world.png'
            grid = strip['frames'][str(frame)]
            image = Image.new('RGBA', (400, 240), 'white')
            image.alpha_composite(shade_raster(grid), (160, 24))
            image.save(png)
            proof = verify_rendered_poses(root, png, state)['actors'][0]
            self.assertEqual(proof['dither'], 'shade-phase-0')
            self.assertEqual(proof['source_frame'], frame)
            self.assertEqual(proof['opaque_pixels_checked'], 704)
            event_art = Image.new('RGBA', (400, 240), 'white')
            event_art.alpha_composite(raster(grid), (160, 24))
            event_art.save(png)
            with self.assertRaisesRegex(ProtocolError, 'source pose mismatch'):
                verify_rendered_poses(root, png, state)
            turned = Image.new('RGBA', (400, 240), 'white')
            turned.alpha_composite(shade_raster(strip['frames'][str(strip['standing']['up'])]), (160, 24))
            turned.save(png)
            with self.assertRaisesRegex(ProtocolError, 'source pose mismatch'):
                verify_rendered_poses(root, png, state)

    def test_packages_record_keeps_untalked_pewter_on_event_art(self):
        from PIL import Image
        from tools.harness.motion_journey import shade_raster, verify_rendered_poses
        from tools.visual.event_art import raster
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            repo = Path(__file__).resolve().parents[2]
            manifest = json.loads((repo / 'Source/data/sourceMaps.json').read_text())
            entry = manifest['maps']['PewterGym']
            relatives = [
                'data/sourceMaps.json', entry['path'], 'data/pewterSlice/sprites.json',
                'data/vermilionPreparation/packages.json',
            ]
            self._stage_pose(root, relatives)
            definition = json.loads((root / 'Source' / entry['path']).read_text())
            event = next(item for item in definition['events']['objects'] if item['id'].endswith(':objects:1'))
            sprites = json.loads((root / 'Source/data/pewterSlice/sprites.json').read_text())
            strip = sprites['sprites'][sprites['mapping'][event['sprite']]['name']]
            frame = strip['standing']['down']
            state = {
                'zone_id': entry['id'], 'zone': entry['key'], 'camera': {'x': 0, 'y': 0},
                'npcs': [{
                    'source_event_id': event['id'], 'pixel_x': 160, 'pixel_y': 24,
                    'facing': 'down', 'interacted': False,
                    'motion': {'phase': 'static', 'tick': 0},
                }],
            }
            png = root / 'world.png'
            grid = strip['frames'][str(frame)]
            image = Image.new('RGBA', (400, 240), 'white')
            image.alpha_composite(raster(grid), (160, 24))
            image.save(png)
            proof = verify_rendered_poses(root, png, state)['actors'][0]
            self.assertEqual(proof['dither'], 'event-art')
            self.assertGreater(proof['opaque_pixels_checked'], 32)
            shade = Image.new('RGBA', (400, 240), 'white')
            shade.alpha_composite(shade_raster(grid), (160, 24))
            shade.save(png)
            with self.assertRaisesRegex(ProtocolError, 'source pose mismatch'):
                verify_rendered_poses(root, png, state)

    def test_bellsprout_plan_uses_tackle_and_the_real_wartortle_line(self):
        import time
        from tools.harness.cerulean_journey import (
            SPECIES_BASES, bellsprout_plan, calc_stats, gen5_damage, misty_margin,
        )
        ivs = {'hp': 22, 'atk': 9, 'def': 24, 'spa': 16, 'spd': 7, 'spe': 25}
        evs = {'hp': 25, 'atk': 0, 'def': 53, 'spa': 1, 'spd': 0, 'spe': 28}
        stats = calc_stats(SPECIES_BASES['wartortle'], 16, ivs, evs, 22)
        self.assertEqual(stats, {'maxHP': 49, 'atk': 26, 'def': 36, 'spa': 28, 'spd': 34, 'spe': 25})
        tackles = {gen5_damage(16, 50, 26, 44, roll, False, 1.0) for roll in range(85, 101)}
        self.assertEqual(tackles, {5, 6})
        beams = {gen5_damage(21, 65, 50, 34, roll, True, 0.5) for roll in range(85, 101)}
        self.assertEqual(min(beams), 12)
        self.assertEqual(max(beams), 15)
        neutral = {key: 15 for key in ivs}
        zeros = {key: 0 for key in ivs}
        margin = misty_margin('bellsprout', 20, neutral, zeros, 0)
        self.assertEqual(margin['foes'][0]['species'], 'staryu')
        self.assertEqual(margin['foes'][0]['chosen_move'], 'tackle')
        self.assertEqual(margin['foes'][0]['hp'], 41)
        self.assertEqual(margin['foes'][0]['player_damage'], [26, 32])
        self.assertLess(margin['minimum_rate'], 0.9)
        self.assertIn('Bubble Beam', margin['harden'])
        begun = time.perf_counter()
        plan = bellsprout_plan({
            'species': 'bellsprout', 'level': 12, 'nature_id': 0,
            'individuals': {'ivs': neutral, 'evs': zeros},
        })
        self.assertLess(time.perf_counter() - begun, 2)
        self.assertEqual(plan['level'], 23)
        self.assertEqual(plan['species'], 'weepinbell')
        self.assertEqual(plan['move'], 'vineWhip')
        self.assertGreaterEqual(plan['minimum_rate'], 0.9)
        self.assertEqual(plan['foes'][0]['chosen_move'], 'tackle')
        strong = bellsprout_plan({
            'species': 'bellsprout', 'level': 30, 'nature_id': 3,
            'individuals': {'ivs': {key: 31 for key in ivs}, 'evs': zeros},
        })
        self.assertEqual(strong['level'], 30)
        self.assertLessEqual(strong['level'], 33)
        self.assertEqual(strong['move'], 'vineWhip')
        self.assertGreaterEqual(strong['minimum_rate'], 0.9)

    def _receipt_party(self):
        def mon(species, level, nature, ivs, evs, moves):
            return {
                'species': species, 'level': level, 'nature_id': nature, 'moves': moves,
                'individuals': {'ivs': ivs, 'evs': evs},
            }
        return [
            mon('bellsprout', 13, 22,
                {'hp': 12, 'atk': 26, 'def': 29, 'spa': 24, 'spd': 27, 'spe': 29},
                {'hp': 1, 'atk': 1, 'def': 0, 'spa': 0, 'spd': 0, 'spe': 0},
                ['vineWhip', 'growth', 'wrap']),
            mon('rattata', 8, 11,
                {'hp': 16, 'atk': 4, 'def': 16, 'spa': 18, 'spd': 11, 'spe': 23},
                {'hp': 0, 'atk': 0, 'def': 0, 'spa': 1, 'spd': 0, 'spe': 2},
                ['tackle', 'tailWhip', 'quickAttack']),
            mon('wartortle', 26, 22,
                {'hp': 22, 'atk': 9, 'def': 24, 'spa': 16, 'spd': 7, 'spe': 25},
                {'hp': 37, 'atk': 49, 'def': 68, 'spa': 5, 'spd': 0, 'spe': 57},
                ['tackle', 'bite', 'bubble', 'waterGun']),
        ]

    def test_receipt_party_clears_the_gym_without_a_grind(self):
        from tools.harness.cerulean_journey import (
            GYM_BASES, SPECIES_BASES, _line_at, calc_stats, party_gym_plan,
        )
        party = self._receipt_party()
        wartortle = party[2]['individuals']
        self.assertEqual(
            calc_stats(SPECIES_BASES['wartortle'], 26, wartortle['ivs'], wartortle['evs'], 22),
            {'maxHP': 74, 'atk': 43, 'def': 57, 'spa': 43, 'spd': 52, 'spe': 40})
        bellsprout = party[0]['individuals']
        self.assertEqual(
            calc_stats(SPECIES_BASES['bellsprout'], 13, bellsprout['ivs'], bellsprout['evs'], 22)['maxHP'],
            37)
        rattata = party[1]['individuals']
        self.assertEqual(
            calc_stats(GYM_BASES['rattata'], 8, rattata['ivs'], rattata['evs'], 11)['maxHP'],
            24)
        plan = party_gym_plan(party)
        self.assertTrue(plan['ready'])
        self.assertEqual(plan['lead'], 'wartortle')
        self.assertEqual(plan['level'], 26)
        self.assertEqual(plan['minimum_rate'], 1.0)
        self.assertIs(plan['potions'], False)
        self.assertNotIn('grind_level', plan)
        lines = {line['species']: line for line in plan['lines']}
        self.assertLess(lines['bellsprout']['minimum_rate'], 0.9)
        self.assertLess(lines['rattata']['minimum_rate'], 0.9)
        self.assertEqual(lines['wartortle']['party_index'], 3)
        battles = {battle['name']: battle for battle in lines['wartortle']['battles']}
        self.assertEqual(battles['jr']['foes'], [{
            'species': 'goldeen', 'level': 19, 'hp': 49,
            'player_move': 'bite', 'chosen_move': 'peck',
            'player_damage': [18, 22], 'foe_damage': [4, 5],
        }])
        self.assertEqual(battles['swimmer']['foes'], [
            {'species': 'horsea', 'level': 16, 'hp': 38,
             'player_move': 'bite', 'chosen_move': 'bubble',
             'player_damage': [19, 23], 'foe_damage': [1, 2]},
            {'species': 'shellder', 'level': 16, 'hp': 38,
             'player_move': 'waterGun', 'chosen_move': 'tackle',
             'player_damage': [18, 21], 'foe_damage': [4, 5]},
        ])
        self.assertEqual(battles['misty']['foes'], [
            {'species': 'staryu', 'level': 18, 'hp': 41,
             'player_move': 'bite', 'chosen_move': 'tackle',
             'player_damage': [20, 24], 'foe_damage': [4, 5]},
            {'species': 'starmie', 'level': 21, 'hp': 59,
             'player_move': 'bite', 'chosen_move': 'tackle',
             'player_damage': [26, 32], 'foe_damage': [7, 9]},
        ])
        for battle in battles.values():
            self.assertEqual(battle['minimum_rate'], 1.0)
            self.assertTrue(all(rate == 1.0 for rate in battle['rates'].values()))
        solo = party_gym_plan([party[0]])
        self.assertFalse(solo['ready'])
        self.assertEqual(solo['grind_species'], 'bellsprout')
        self.assertEqual(solo['grind_level'], 21)
        self.assertIs(solo['potions'], False)
        self.assertGreaterEqual(solo['minimum_rate'], 0.9)
        self.assertEqual(_line_at(party[0], 21)['projected'], 'weepinbell')
        self.assertFalse(_line_at(party[0], 20)['ready'])

    def test_ready_wartortle_skips_the_grind(self):
        from tools.harness.cerulean_journey import CeruleanJourney
        party = self._receipt_party()
        journey = CeruleanJourney.__new__(CeruleanJourney)
        journey.summary = {}
        journey.party = lambda: party
        swapped = []

        def field_swap(index, target=1):
            swapped.append((index, target))
            party.insert(target - 1, party.pop(index - 1))

        journey.field_swap = field_swap

        def grass(*args, **kwargs):
            raise AssertionError('a ready line walked the grass')

        journey._grass_until = grass
        journey._phase_bellsprout_grind()
        self.assertEqual(swapped, [(3, 1)])
        self.assertEqual(party[0]['species'], 'wartortle')
        self.assertTrue(journey.summary['misty_plan']['ready'])
        self.assertEqual(journey.summary['misty_plan']['lead'], 'wartortle')

    def test_cerulean_phases_buy_catch_and_grind_before_misty(self):
        from tools.harness.brock_journey import PHASE_NAMES, SLICE_ENDS
        from tools.harness.restarting import packet_keys_ok
        order = (
            'route3-3', 'pewter-side-center', 'moon-rocket', 'moon-fossil', 'route4',
            'cerulean-heal', 'cerulean-mart', 'nugget-bridge', 'catch-bellsprout',
            'bellsprout-grind', 'cerulean-center', 'gym-trainers', 'misty',
            'bill', 'burgled-rocket', 'route5', 'underground', 'route6',
            'vermilion-center', 'vermilion-mart', 'ss-anne', 'teach-cut', 'surge-prep', 'surge',
            'route9', 'rock-tunnel', 'lavender', 'celadon-road', 'celadon-center',
            'celadon-mart', 'erika-prep', 'erika',
            'game-corner', 'hideout-key', 'hideout-giovanni', 'hideout-exit',
            'tower-rival', 'tower-ghost', 'tower-flute',
            'snorlax', 'fuchsia-road', 'safari', 'strength', 'koga-prep', 'koga',
        )
        indexes = [PHASE_NAMES.index(name) for name in order]
        self.assertEqual(indexes, sorted(indexes))
        self.assertEqual(PHASE_NAMES[PHASE_NAMES.index('brock') + 1], 'route3-2')
        self.assertEqual(PHASE_NAMES[-1], 'koga')
        self.assertIn('misty', SLICE_ENDS)
        self.assertIn('surge', SLICE_ENDS)
        self.assertIn('erika', SLICE_ENDS)
        self.assertNotIn('koga', SLICE_ENDS)
        self.assertNotIn('nugget-rival', PHASE_NAMES)
        for name in order[:-1]:
            self.assertIn(name, SLICE_ENDS)
        base = {'schema': 1, 'kind': 'brock-saved', 'build_id': 'b', 'session_id': 's', 'state': {'zone_id': 'x'}}
        self.assertTrue(packet_keys_ok({**base, 'segment': 'nugget-bridge', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'gym-trainers', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'surge-prep', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'route9', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'erika', 'segment_complete': True}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'game-corner', 'segment_complete': False}))
        self.assertTrue(packet_keys_ok({**base, 'segment': 'koga', 'segment_complete': True}))
        self.assertFalse(packet_keys_ok({**base, 'segment': 'nugget-rival'}))

    def _badge_party(self):
        """Cascade Badge menu save. Wartortle leads. Do not reuse the pre-badge helper."""
        def mon(species, level, nature, ivs, evs, moves):
            return {
                'species': species, 'level': level, 'nature_id': nature, 'moves': moves,
                'individuals': {'ivs': ivs, 'evs': evs},
            }
        return [
            mon('wartortle', 27, 22,
                {'hp': 22, 'atk': 9, 'def': 24, 'spa': 16, 'spd': 7, 'spe': 25},
                {'hp': 37, 'atk': 50, 'def': 68, 'spa': 5, 'spd': 0, 'spe': 60},
                ['tackle', 'bite', 'bubble', 'waterGun']),
            mon('rattata', 8, 11,
                {'hp': 16, 'atk': 4, 'def': 16, 'spa': 18, 'spd': 11, 'spe': 23},
                {'hp': 0, 'atk': 0, 'def': 0, 'spa': 1, 'spd': 0, 'spe': 2},
                ['tackle', 'tailWhip', 'quickAttack']),
            mon('bellsprout', 13, 22,
                {'hp': 12, 'atk': 26, 'def': 29, 'spa': 24, 'spd': 27, 'spe': 29},
                {'hp': 1, 'atk': 1, 'def': 0, 'spa': 0, 'spd': 0, 'spe': 0},
                ['vineWhip', 'growth', 'wrap']),
        ]

    def test_badge_party_needs_a_diglett_for_surge(self):
        from tools.harness.cerulean_journey import (
            SPECIES_BASES, SURGE_TRAINERS, _first_surge_level, _line_at, calc_stats,
            diglett_candidate, party_surge_plan,
        )
        party = self._badge_party()
        wartortle = party[0]['individuals']
        self.assertEqual(
            calc_stats(SPECIES_BASES['wartortle'], 27, wartortle['ivs'], wartortle['evs'], 22)['maxHP'],
            77)
        plan = party_surge_plan(party, diglett_candidate())
        self.assertFalse(plan['ready'])
        self.assertEqual(plan['lead'], 'diglett')
        self.assertEqual(plan['level'], 22)
        self.assertEqual(plan['minimum_rate'], 1.0)
        self.assertEqual(plan['catch'], 'diglett')
        self.assertEqual(plan['grind_species'], 'diglett')
        self.assertEqual(plan['grind_level'], 22)
        self.assertEqual(plan['candidate_level'], 22)
        self.assertEqual(plan['candidate_rate'], 1.0)
        self.assertIs(plan['potions'], False)
        lines = {line['species']: line for line in plan['lines']}
        self.assertEqual(lines['wartortle']['minimum_rate'], 0.0)
        self.assertEqual(lines['rattata']['minimum_rate'], 0.0)
        self.assertEqual(lines['bellsprout']['minimum_rate'], 0.0)
        surge = {battle['name']: battle for battle in lines['wartortle']['battles']}['surge']
        self.assertEqual(surge['minimum_rate'], 0.0)
        self.assertEqual(_first_surge_level(party[2])['level'], 30)
        self.assertEqual(_first_surge_level(party[0])['level'], 36)
        self.assertEqual(_first_surge_level(party[1])['level'], 29)
        early = diglett_candidate(19)
        self.assertFalse(_line_at(early, 19, trainers=SURGE_TRAINERS)['ready'])
        almost = diglett_candidate(21)
        self.assertFalse(_line_at(almost, 21, trainers=SURGE_TRAINERS)['ready'])
        ready = _line_at(diglett_candidate(22), 22, trainers=SURGE_TRAINERS)
        self.assertTrue(ready['ready'])
        self.assertEqual(ready['minimum_rate'], 1.0)
        raichu = {row['species']: row for row in {battle['name']: battle for battle in ready['battles']}['surge']['foes']}['raichu']
        self.assertEqual(raichu['chosen_move'], 'growl')
        self.assertEqual(raichu['foe_damage'], [0, 0])
        taught = dict(party[2], moves=['vineWhip', 'growth', 'wrap', 'cut'])
        scored = _line_at(taught, 13, trainers=SURGE_TRAINERS)
        self.assertTrue(all(row['player_move'] == 'vineWhip' for battle in scored['battles'] for row in battle['foes']))

    def test_anne_rival_for_squirtle_is_ivysaur(self):
        from tools.harness.cerulean_journey import ANNE_RIVAL, anne_rival_row
        export = json.loads((Path(__file__).resolve().parents[2] / 'Source/dev/vermilionJourney.json').read_text())
        row = anne_rival_row(export['trainers'][ANNE_RIVAL], 'squirtle')
        self.assertEqual(row['payout'], 1300)
        self.assertEqual(
            [(mon['species'], mon['level']) for mon in row['party']],
            [('pidgeotto', 19), ('raticate', 16), ('kadabra', 18), ('ivysaur', 20)])
        charmander = anne_rival_row(export['trainers'][ANNE_RIVAL], 'charmander')
        self.assertEqual(charmander['party'][-1]['species'], 'wartortle')

    def test_vermilion_mart_buys_repels(self):
        from tools.harness.cerulean_journey import CeruleanJourney, ProtocolError
        journey = CeruleanJourney.__new__(CeruleanJourney)
        journey.stage = 'cerulean'
        journey._vermilion_ready = True
        journey._ensure_vermilion = lambda: None
        journey.export = {'shops': {'pokered:VERMILION_MART:objects:1': {
            'stock': ['pokeBall', 'superPotion', 'repel'],
            'prices': {'repel': 350, 'superPotion': 700},
        }}}
        journey.zone = lambda name: {'VermilionMart': 'pokered:VERMILION_MART'}[name]
        bought = []
        held = {'repel': 0}
        journey.quantity = lambda item: held[item]
        journey.inventory = lambda: {'money': 9055}
        journey.travel = lambda zone: None

        def buy(clerk, item, count, price):
            bought.append((item, count, price))
            held[item] += count

        journey.buy_item = buy
        journey._phase_vermilion_mart()
        self.assertEqual(bought, [('repel', 5, 350)])
        held['repel'] = 0
        journey.inventory = lambda: {'money': 0}
        with self.assertRaises(ProtocolError):
            journey._phase_vermilion_mart()

    def test_bill_pc_waits_for_the_deferred_hidden_dispatch(self):
        from tools.harness.cerulean_journey import CeruleanJourney, PC
        journey = CeruleanJourney.__new__(CeruleanJourney)
        journey.state = {'root': 'overworld', 'event': {'id': 'pokered:BILLS_HOUSE:objects:1'}}
        flags = {'EVENT_BILL_SAID_USE_CELL_SEPARATOR': True}
        journey.flag = lambda name: flags.get(name, False)
        journey.zone = lambda name: name
        journey.travel = lambda zone: None
        journey.interact = lambda source_id=None: None
        journey.export = {'bill_pc_player': {'id': PC, 'facing': 'up', 'x': 1, 'y': 5}}

        class Model:
            padding = 2
            collision = [[0] * 8 for _ in range(8)]

            def inside(self, point):
                return True

        journey.model = lambda: Model()
        journey.navigate = lambda point: None
        journey.face = lambda facing: None
        calls = []

        def send(*commands):
            calls.append(commands)
            if commands == ('wait 12',):
                journey.state = {'root': 'event', 'event': {'id': PC, 'phase': 'dialog'}}

        def drain():
            calls.append(('drain',))
            flags['EVENT_USED_CELL_SEPARATOR_ON_BILL'] = True
            flags['EVENT_MET_BILL'] = True
            flags['EVENT_MET_BILL_2'] = True

        journey.send = send
        journey.drain = drain
        journey.checkpoint = lambda name: calls.append(('checkpoint', name))
        journey.bill_scene()
        self.assertEqual(calls, [
            ('press a',),
            ('wait 12',),
            ('drain',),
            ('checkpoint', 'cerulean-bill-restored'),
        ])

    def test_burgled_rocket_is_reached_through_the_house(self):
        city = self._source_model('CeruleanCity')
        house = self._source_model('CeruleanTrashedHouse')
        with self.assertRaisesRegex(ProtocolError, 'no source-valid Brock path'):
            city.path((20, 0), {(30, 7), (30, 9)}, set())
        self.assertTrue(city.path((20, 0), {(27, 11)}, set(), {(27, 11)}))
        self.assertTrue(city.path((27, 9), {(30, 7), (30, 9)}, set()))
        self.assertTrue(house.path((4, 7), {(5, 0)}, set(), {(4, 7), (5, 7), (5, 0)}))

    def test_burgled_rocket_leaves_by_the_north_door_before_the_fight(self):
        from tools.harness.cerulean_journey import CeruleanJourney, THIEF
        journey = CeruleanJourney.__new__(CeruleanJourney)
        journey._ensure_vermilion = lambda: None
        journey._segment_save_due = lambda: False
        beaten = {'thief': False}
        journey.defeated = lambda trainer_id: beaten['thief']
        journey.zone = lambda name: {
            'CeruleanTrashedHouse': 'pokered:CERULEAN_TRASHED_HOUSE',
            'CeruleanCity': 'pokered:CERULEAN_CITY',
        }[name]
        journey.state = {'zone_id': 'pokered:ROUTE_25'}
        journey.position = lambda: (45, 4)
        journey.quantity = lambda item: 1 if beaten['thief'] and item == 'tm28' else 0
        journey.flag = lambda name: beaten['thief'] and name in {
            'EVENT_BEAT_CERULEAN_ROCKET_THIEF', 'TOGGLE_CERULEAN_ROCKET'}
        calls = []

        def travel(zone):
            calls.append(('travel', zone))
            journey.state = {'zone_id': zone}

        def warp(zone, event_id=None):
            calls.append(('warp', zone, event_id))
            journey.state = {'zone_id': zone}

        def fight(trainer_id):
            calls.append(('fight', trainer_id))
            beaten['thief'] = True

        journey.travel = travel
        journey.warp = warp
        journey.fight = fight
        journey._phase_burgled_rocket()
        self.assertEqual(calls, [
            ('travel', 'pokered:CERULEAN_TRASHED_HOUSE'),
            ('warp', 'pokered:CERULEAN_CITY', 'pokered:CERULEAN_TRASHED_HOUSE:warps:3'),
            ('fight', THIEF),
            ('travel', 'pokered:CERULEAN_TRASHED_HOUSE'),
        ])

    def test_ticket_hides_the_doorstep_guard_and_opens_the_house(self):
        import tempfile
        from tools.harness.cerulean_journey import CeruleanJourney
        repo = Path(__file__).resolve().parents[2]
        models, manifest, compact = self._kanto_models()
        keep = {
            'pokered:ROUTE_25', 'pokered:ROUTE_24',
            'pokered:CERULEAN_CITY', 'pokered:CERULEAN_TRASHED_HOUSE',
        }
        models = {zone: model for zone, model in models.items() if zone in keep}
        export = json.loads((repo / 'Source/dev/ceruleanJourney.json').read_text())
        city = models['pokered:CERULEAN_CITY']
        house = models['pokered:CERULEAN_TRASHED_HOUSE']
        doorstep = (27, 12)
        east_cop = (28, 12)
        defeated = {
            trainer_id: True
            for trainer_id, row in export['trainers'].items()
            if row.get('map_id') in {'pokered:ROUTE_24', 'pokered:ROUTE_25'}
        }

        def driver(ticket):
            journey = CeruleanJourney.for_segment(
                None, tempfile.mkdtemp(), {'name': 'brock-continue', 'segment': 'brock'})
            journey.models = models
            journey.map_manifest = manifest
            journey.doors = compact['door_tiles']
            journey.source_trainers = export['trainers']
            journey.state = {
                'zone_id': 'pokered:ROUTE_25',
                'player': {'x': 45, 'y': 4, 'facing': 'down'},
                'npcs': [],
                'session': {'flags': {
                    'trainers': dict(defeated),
                    'quest': {'EVENT_GOT_SS_TICKET': True} if ticket else {},
                }},
            }
            journey._block_trainers()
            return journey

        closed = driver(False)
        self.assertIn(doorstep, closed._route_blocks[city.name])
        self.assertNotIn(east_cop, closed._route_blocks[city.name])
        with self.assertRaisesRegex(ProtocolError, 'no bounded staged source route'):
            closed.route_portal(house.name)

        opened = driver(True)
        self.assertNotIn(doorstep, opened._route_blocks[city.name])
        self.assertIn(east_cop, opened._route_blocks[city.name])
        self.assertIn((30, 8), opened._route_blocks[city.name])
        self.assertIsNotNone(opened.route_portal(house.name))
        door = next(event for event in city.events['warps'] if event['id'].endswith(':warps:1'))
        city.path((20, 0), {(door['x'], door['y'])}, opened._route_blocks[city.name], {(door['x'], door['y'])})
        landed = opened.project_warp(city, door)
        self.assertEqual(landed[0], house.name)
        north = next(event for event in house.events['warps'] if event['id'].endswith(':warps:3'))
        house.path(
            landed[1], {(north['x'], north['y'])},
            opened._route_blocks[house.name], {(north['x'], north['y'])})
        yard = opened.project_warp(house, north)
        self.assertEqual(yard, (city.name, (27, 9)))
        city.path((27, 9), {(30, 7), (30, 9)}, opened._route_blocks[city.name])

    def _source_model(self, name):
        from tools.harness.brock_journey import SourceGeometry
        repo = Path(__file__).resolve().parents[2]
        manifest = json.loads((repo / 'Source/data/sourceMaps.json').read_text())
        compact = json.loads((repo / 'Source/data/sourceMapCache/compact.json').read_text())
        entry = manifest['maps'][name]
        raw = json.loads((repo / 'Source' / entry['path']).read_text())
        desc = compact['maps'][name]
        tiles = [[compact['tiles'][desc['palette'][int(row[x:x + 2], 16) - 1]]
                  for x in range(0, len(row), 2)] for row in desc['tile_rows']]
        collision = [[1 if str(y * entry['width'] + x + 1) in desc['blocked'] else tile['collision']
                      for x, tile in enumerate(row)] for y, row in enumerate(tiles)]
        events = {kind: [dict(event, x=event['x'] + entry['padding']) for event in values]
                  for kind, values in raw['events'].items()}
        model = SourceGeometry(
            entry['id'], collision,
            [[tile['terrain']['grass'] for tile in row] for row in tiles],
            [[tile['terrain']['foot_tile'] for tile in row] for row in tiles],
            raw['directional_rules']['ledges'], raw['directional_rules']['forbidden_tile_pairs'], events)
        model.padding = entry['padding']
        model.signs = {point for point in model.signs if model.collision[point[1]][point[0]]}
        model.counter_feet = tuple(raw['tileset']['counter_tiles'])
        return model

    def test_route24_entrances_have_no_grass_lane_outside_sight(self):
        from tools.harness.brock_journey import route_blocks, training_lane
        repo = Path(__file__).resolve().parents[2]
        export = json.loads((repo / 'Source/dev/ceruleanJourney.json').read_text())
        model = self._source_model('Route24')
        trainers = [row for row in export['trainers'].values() if row.get('map_id') == model.name]
        blocked = route_blocks({model.name: model}, trainers, set())[model.name]
        for origin in ((10, 35), (11, 35), (13, 35), (14, 35)):
            with self.assertRaisesRegex(ProtocolError, 'no reachable reciprocal source grass lane'):
                training_lane(model, origin, blocked)
        route25 = self._source_model('Route25')
        trainers25 = [row for row in export['trainers'].values() if row.get('map_id') == route25.name]
        blocked25 = route_blocks({route25.name: route25}, trainers25, set())[route25.name]
        self.assertEqual(training_lane(route25, (0, 4), blocked25), ((2, 4), (2, 5)))
        for goal in ((19, 4), (19, 5), (19, 6)):
            with self.assertRaisesRegex(ProtocolError, 'no source-valid Brock path'):
                model.path((10, 35), {goal}, blocked)

    def test_route24_from_cerulean_plans_the_bridge_then_reaches_grass(self):
        from tools.harness.brock_journey import plan_required_fights, reciprocal_grass, route_blocks, training_lane
        repo = Path(__file__).resolve().parents[2]
        export = json.loads((repo / 'Source/dev/ceruleanJourney.json').read_text())
        model = self._source_model('Route24')
        trainers = [row for row in export['trainers'].values() if row.get('map_id') == model.name]
        grass = reciprocal_grass(model)
        expected = [f'pokered:ROUTE_24:objects:{index}' for index in (7, 6, 5, 4, 3)]
        for origin in ((10, 35), (11, 35)):
            plan = plan_required_fights(model, origin, grass, trainers)
            self.assertEqual(plan, expected)
            blocked = route_blocks({model.name: model}, trainers, set(plan))[model.name]
            self.assertEqual(training_lane(model, origin, blocked), ((4, 18), (4, 19)))
            self.assertEqual(plan_required_fights(model, origin, grass, trainers, set(plan)), [])
        route25 = self._source_model('Route25')
        trainers25 = [row for row in export['trainers'].values() if row.get('map_id') == route25.name]
        self.assertEqual(plan_required_fights(route25, (0, 4), reciprocal_grass(route25), trainers25), [])
        # The Cerulean Center tile is a wall on Route 24. Planning from it is
        # the live stop after a heal. The phase walks back to the bridge first,
        # and a tile already on the route does not.
        beaten = set(expected)
        with self.assertRaisesRegex(ProtocolError, 'no trainer opens a path to the required goal'):
            plan_required_fights(model, (3, 3), grass, trainers, beaten)
        import tempfile
        from tools.harness.brock_journey import SegmentYield
        from tools.harness.cerulean_journey import CeruleanJourney
        import tools.harness.cerulean_journey as cerulean_journey
        driver = CeruleanJourney.for_segment(
            None, tempfile.mkdtemp(), {'name': 'brock-continue', 'segment': 'brock'})
        driver.models = {model.name: model}
        driver.source_trainers = {}
        driver.zone = lambda name: model.name
        driver._block_trainers = lambda spare=None: None
        driver.state = {
            'zone_id': 'pokered:CERULEAN_POKECENTER',
            'player': {'x': 3, 'y': 3, 'facing': 'up'},
        }
        walked = []

        def travel(zone, goal=None):
            walked.append((zone, set(goal) if goal is not None else None))
            raise SegmentYield()

        driver.travel = travel
        driver.defeated = lambda trainer_id: trainer_id != 'pokered:ROUTE_24:objects:1'
        with self.assertRaises(SegmentYield):
            driver._phase_nugget_bridge()
        self.assertEqual(walked, [(model.name, {(10, 35), (11, 35)})])
        driver.state = {'zone_id': model.name, 'player': {'x': 10, 'y': 19, 'facing': 'up'}}
        walked.clear()
        fought = []
        driver.travel = lambda zone, goal=None: walked.append('back')
        driver.fight = lambda trainer_id: fought.append(trainer_id)

        def defeated(trainer_id):
            if trainer_id == 'pokered:ROUTE_24:objects:1':
                return trainer_id in fought
            return True

        driver.defeated = defeated
        driver.flag = lambda name: bool(fought)
        driver.quantity = lambda item: 1 if fought else 0
        original_plan = cerulean_journey.plan_required_fights
        original_grass = cerulean_journey.reciprocal_grass
        cerulean_journey.plan_required_fights = lambda model, origin, goals, trainers, defeated: fought.append(origin) or []
        cerulean_journey.reciprocal_grass = lambda model: {(4, 18)}
        try:
            driver._phase_nugget_bridge()
        finally:
            cerulean_journey.plan_required_fights = original_plan
            cerulean_journey.reciprocal_grass = original_grass
        self.assertEqual(walked, [])
        self.assertEqual(fought, [(10, 19), 'pokered:ROUTE_24:objects:1'])

    def test_lead_needs_seventy_percent_before_a_fight_or_a_floor(self):
        from tools.harness.cerulean_journey import field_heal_choice, lead_ready
        self.assertFalse(lead_ready(41, 59))
        self.assertTrue(lead_ready(42, 59))
        self.assertIsNone(field_heal_choice(42, 59, 0))
        # 13 + 20 is still under 70%, so the Potion is kept and the Center heals.
        self.assertEqual(field_heal_choice(13, 59, 0), ("center",))
        self.assertEqual(field_heal_choice(13, 59, 1), ("center",))
        self.assertEqual(field_heal_choice(13, 59, 2), ("potion", 2))
        self.assertEqual(field_heal_choice(40, 59, 1), ("potion", 1))

    def test_battle_potion_only_under_35_when_the_enemy_hit_could_ko(self):
        from tools.harness.cerulean_journey import battle_potion_for_knockout
        player = {"hp": 20, "maxHP": 59}
        bag = {"quantities": {"potion": 1}}
        enemy = {"attackerSide": "enemy", "lastDamage": 20}
        self.assertEqual(battle_potion_for_knockout(player, bag, enemy), "potion")
        # A critical hit is twice the observed damage.
        self.assertEqual(battle_potion_for_knockout(player, bag, {"attackerSide": "enemy", "lastDamage": 11}), "potion")
        self.assertIsNone(battle_potion_for_knockout(player, bag, {"attackerSide": "enemy", "lastDamage": 8}))
        self.assertIsNone(battle_potion_for_knockout({"hp": 21, "maxHP": 59}, bag, enemy))
        self.assertIsNone(battle_potion_for_knockout(player, bag, {"attackerSide": "player", "lastDamage": 40}))
        self.assertIsNone(battle_potion_for_knockout(player, {"quantities": {"potion": 0}}, enemy))

    def test_koga_level_cap_includes_a_level_42_lead(self):
        from tools.harness import cerulean_journey as cerulean
        from tools.harness.protocol import ProtocolError
        self.assertEqual(cerulean.koga_level_cap(42), 50)
        self.assertEqual(cerulean.koga_level_cap(45), 53)
        self.assertEqual(cerulean.koga_level_cap(10), 50)
        player = {"hp": 20, "maxHP": 59, "status": "poison"}
        both = {"quantities": {"potion": 1, "superPotion": 1, "fullHeal": 1, "antidote": 1}}
        knockout = {"attackerSide": "enemy", "lastDamage": 20}
        self.assertEqual(cerulean.battle_potion_for_knockout(player, both, knockout), "superPotion")
        self.assertEqual(
            cerulean.battle_potion_for_knockout(
                {"hp": 40, "maxHP": 59, "status": "badPoison"}, both, knockout),
            "fullHeal")
        self.assertEqual(
            cerulean.battle_potion_for_knockout(
                {"hp": 20, "maxHP": 59, "status": "poison"},
                {"quantities": {"antidote": 2, "potion": 1}},
                {"attackerSide": "enemy", "lastDamage": 8}),
            "antidote")
        seen = []
        mon = {"species": "blastoise", "level": 42}

        def at_fifty(member, level, battles=None, trainers=None, assume_hit=False, stock=None):
            seen.append(level)
            ready = level >= 50
            return {
                "species": member["species"], "level": level, "minimum_rate": 1.0 if ready else 0.0,
                "ready": ready, "battles": [],
            }

        original = cerulean._line_at
        cerulean._line_at = at_fifty
        try:
            found = cerulean._first_koga_level(mon)
            self.assertEqual(seen[0], 42)
            self.assertEqual(seen[-1], 50)
            self.assertNotIn(41, seen)
            self.assertEqual(found["level"], 50)
            seen.clear()

            def already(member, level, battles=None, trainers=None, assume_hit=False, stock=None):
                seen.append(level)
                return {
                    "species": member["species"], "level": level, "minimum_rate": 1.0,
                    "ready": True, "battles": [],
                }

            cerulean._line_at = already
            found = cerulean._first_koga_level(mon)
            self.assertEqual(found["level"], 42)
            self.assertEqual(seen, [42])

            def never(member, level, battles=None, trainers=None, assume_hit=False, stock=None):
                return {
                    "species": member["species"], "level": level, "minimum_rate": 0.0,
                    "ready": False, "battles": [],
                }

            cerulean._line_at = never
            cerulean._KOGA_PLAN_CACHE.clear()
            with self.assertRaises(ProtocolError) as caught:
                cerulean.party_koga_plan([dict(mon)])
            self.assertNotIn("40", str(caught.exception))
            self.assertNotIn("without a Potion", str(caught.exception))
        finally:
            cerulean._line_at = original
            cerulean._KOGA_PLAN_CACHE.clear()

    def test_koga_mart_purchase_is_one_batch_that_closes_the_list(self):
        from tools.harness import fuchsia_journey as fuchsia
        from tools.harness.journeys import lookup
        from tools.harness.protocol import ProtocolError
        stock = ["ultraBall", "greatBall", "superPotion", "revive", "fullHeal", "superRepel"]
        commands = fuchsia.koga_mart_purchase_commands(stock.index("superPotion"), 6)
        self.assertEqual(commands[:3], ["press down", "press down", "press a"])
        self.assertEqual(commands.count("press up"), 5)
        self.assertEqual(commands[-2:], ["press b", "press b"])
        self.assertGreater(len(commands), 1)
        self.assertEqual(
            fuchsia.koga_mart_purchase_commands(0, 1),
            ["press a", "press a", "press a", "press a", "press b", "press b"])
        with self.assertRaises(ProtocolError):
            fuchsia.koga_mart_purchase_commands(-1, 1)

        sent = []

        class Buyer:
            def __init__(self):
                self.export = {"shops": {"clerk": {"stock": list(stock), "prices": {"superPotion": 700}}}}
                self.state = {"root": "overworld"}
                self.have = 4
                self.money = 10000

            def require_shop_stock(self, clerk, item):
                return None

            def inventory(self):
                return {"money": self.money}

            def quantity(self, item):
                return self.have if item == "superPotion" else 0

            def interact(self, source_id=None):
                self.state = {"root": "shop", "shop": {"phase": "mode", "menu": {"selected": 1}}}

            def select(self, path, index, bound=24):
                return None

            def require(self, **values):
                for path, expected in values.items():
                    actual = lookup(self.state, path)
                    if actual != expected:
                        raise ProtocolError(f"journey expected {path}={expected!r}, got {actual!r}")

            def send(self, *commands):
                sent.append(commands)
                if commands == ("press a",):
                    self.state = {"root": "shop", "shop": {"phase": "browse", "item": "ultraBall"}}
                else:
                    self.have = 10
                    self.money = 5800
                    self.state = {"root": "overworld", "overworld": "explore", "player": {"settled": True}}

            def drain(self):
                self.drained = True

        buyer = Buyer()
        self.assertEqual(fuchsia._buy_koga_reserved(buyer, "clerk", "superPotion", 10, 2000), 6)
        self.assertEqual(sent[0], ("press a",))
        self.assertEqual(sent[1], tuple(commands))
        self.assertEqual(len(sent), 2)
        self.assertTrue(buyer.drained)

    def test_route15_grass_is_east_of_the_gate(self):
        """The west road stops at the gatehouse. Grass starts on the far side."""
        from tools.harness.brock_journey import SourceGeometry, trainer_sight_cells, training_lane
        root = Path(__file__).resolve().parents[2]

        def load_model(relative, pad):
            data = json.loads((root / "Source" / relative).read_text())
            width, height = data["dimensions"]["cells"]
            runtime = max(13, width)
            collision = [[1] * runtime for _ in range(height)]
            grass = [[False] * runtime for _ in range(height)]
            feet = [[None] * runtime for _ in range(height)]
            for y in range(height):
                for x in range(width):
                    terrain = data["grids"][data["tile_ids"][y][x] - 1]["terrain"]
                    collision[y][x + pad] = data["collision"][y][x]
                    grass[y][x + pad] = terrain["grass"]
                    feet[y][x + pad] = terrain["foot_tile"]
            events = {kind: [dict(event, x=event["x"] + pad) for event in rows]
                      for kind, rows in data["events"].items()}
            model = SourceGeometry(
                data["id"], collision, grass, feet,
                data["directional_rules"]["ledges"],
                data["directional_rules"]["forbidden_tile_pairs"], events)
            model.padding = pad
            model.signs = {point for point in model.signs if model.collision[point[1]][point[0]]}
            return model

        route = load_model("data/midgameSouth/Route15.json", 0)
        gate = load_model("data/midgameSouth/Route15Gate1F.json", 2)
        records = {}
        cache = root / "Source/data/contentCache"
        for path in cache.glob("package-*-trainers-trainers.json"):
            records.update(json.loads(path.read_text())["records"])
        sight = set()
        for trainer_id, digest in records.items():
            if not str(trainer_id).startswith("pokered:ROUTE_15:objects:"):
                continue
            chunk = json.loads((cache / "chunks-v2" / digest[:2] / (digest + ".json")).read_text())
            sight.update(trainer_sight_cells(route, chunk))
        objects = {(event["x"], event["y"]) for event in route.events["objects"]}
        occupied = objects | sight
        west = next(event for event in route.events["warps"] if event["source_index"] == 2)
        east = next(event for event in route.events["warps"] if event["source_index"] == 4)
        self.assertEqual((west["x"], west["y"]), (7, 9))
        self.assertEqual((east["x"], east["y"]), (14, 9))
        with self.assertRaisesRegex(ProtocolError, "no reachable reciprocal source grass lane"):
            training_lane(route, (0, 9), occupied)
        lane = training_lane(route, (14, 9), occupied)
        self.assertEqual(lane, ((18, 9), (18, 8)))
        self.assertTrue(all(route.grass[y][x] and (x, y) not in sight and (x, y) not in objects for x, y in lane))
        door = next(event for event in gate.events["warps"] if event["source_index"] == 2)
        exit_door = next(event for event in gate.events["warps"] if event["source_index"] == 4)
        crossed = gate.path((door["x"], door["y"]), {(exit_door["x"], exit_door["y"])}, set(), {(exit_door["x"], exit_door["y"])})
        self.assertGreater(len(crossed), 0)
        self.assertNotIn((6, 1), [step.destination for step in crossed])

    def test_route15_grind_crosses_the_gate_when_the_west_road_has_no_lane(self):
        from tools.harness import cerulean_journey as cerulean
        from tools.harness.cerulean_journey import CeruleanJourney
        from tools.harness import fuchsia_journey as fuchsia

        class Walker:
            def __init__(self, x):
                self.state = {"zone_id": "pokered:ROUTE_15", "player": {"x": x, "y": 9}}
                self.warps = []

            def zone(self, name):
                return {"Route15": "pokered:ROUTE_15", "Route15Gate1F": "pokered:ROUTE_15_GATE_1F"}[name]

            def position(self):
                return self.state["player"]["x"], self.state["player"]["y"]

            def occupied(self):
                return set()

            def model(self):
                return type("Model", (), {})()

            def _block_trainers(self):
                return None

            def warp(self, target_id, event_id=None):
                self.warps.append((target_id, event_id))
                if target_id.endswith("GATE_1F"):
                    self.state["zone_id"] = target_id
                    self.state["player"] = {"x": 2, "y": 5}
                else:
                    self.state["zone_id"] = "pokered:ROUTE_15"
                    self.state["player"] = {"x": 14, "y": 9}

        Walker._enter_route15_east = fuchsia._enter_route15_east
        original = cerulean.training_lane

        def west_closed(model, origin, occupied):
            if origin[0] <= 10:
                raise ProtocolError("no reachable reciprocal source grass lane")
            return ((18, 9), (18, 8))

        cerulean.training_lane = west_closed
        try:
            walker = Walker(0)
            self.assertEqual(CeruleanJourney._reach_grass(walker, ("Route15",)), ((18, 9), (18, 8)))
            self.assertEqual(walker.warps, [
                ("pokered:ROUTE_15_GATE_1F", "pokered:ROUTE_15:warps:2"),
                ("pokered:ROUTE_15", "pokered:ROUTE_15_GATE_1F:warps:4"),
            ])
            east = Walker(14)
            self.assertIsNone(fuchsia._enter_route15_east(east))
            self.assertEqual(east.warps, [])
            parked = Walker(14)

            def nowhere(model, origin, occupied):
                raise ProtocolError("no reachable reciprocal source grass lane")

            cerulean.training_lane = nowhere
            with self.assertRaisesRegex(ProtocolError, "no grass lane outside trainer sight on Route15"):
                CeruleanJourney._reach_grass(parked, ("Route15",))
            self.assertEqual(parked.warps, [])
        finally:
            cerulean.training_lane = original

    def test_soul_badge_seal_heals_through_the_good_rod_house(self):
        from tools.harness import fuchsia_journey as fuchsia

        legs = []

        class Walker:
            def _require_soul_badge(self):
                return None

            def _set_leg(self, names):
                legs.append(tuple(names))

            def _pond_surf(self):
                self.pond_leg = legs[-1]

            def heal_here(self, name):
                self.heal = (name, legs[-1])

            def checkpoint(self, label):
                self.label = label

        walker = Walker()
        fuchsia._seal_soul_badge(walker)
        self.assertIn("FuchsiaGoodRodHouse", walker.pond_leg)
        self.assertEqual(walker.heal, ("FuchsiaPokecenter", fuchsia.STRENGTH_LEG))
        self.assertEqual(legs[-1], fuchsia.KOGA_LEG[:3])
        self.assertEqual(walker.label, "fuchsia-koga-badge-tm06")

    def test_route6_pidgey_spends_water_gun_when_tackle_cannot_finish(self):
        """The live Wartortle at the Route 6 save. Water Gun has 8 PP, so the
        reserve used to spend Tackle. Tackle leaves a 41 HP Pidgey standing.
        """
        from tools.harness.brock_journey import choose_move
        moves = [
            {"key": "tackle", "index": 1, "pp": 21, "power": 50, "category": "physical",
             "effectiveness": 1, "stab": 1, "attack": 46, "defense": 18, "accuracy": 100,
             "effective_accuracy": 100, "effective_power": 50},
            {"key": "bite", "index": 2, "pp": 7, "power": 60, "category": "physical",
             "effectiveness": 1, "stab": 1, "attack": 46, "defense": 18, "accuracy": 100,
             "effective_accuracy": 100, "effective_power": 60},
            {"key": "bubble", "index": 3, "pp": 28, "power": 20, "category": "special",
             "effectiveness": 1, "stab": 1.5, "attack": 46, "defense": 18, "accuracy": 100,
             "effective_accuracy": 100, "effective_power": 20},
            {"key": "waterGun", "index": 4, "pp": 8, "power": 40, "category": "special",
             "effectiveness": 1, "stab": 1.5, "attack": 46, "defense": 18, "accuracy": 100,
             "effective_accuracy": 100, "effective_power": 40},
        ]
        self.assertEqual(choose_move(moves, 28, 41)["key"], "waterGun")
        # Both can finish the wounded Pidgey, so Water Gun stays in reserve.
        self.assertEqual(choose_move(moves, 28, 11)["key"], "tackle")
        # No enemy HP keeps the old reserve. A ghost still sees Normal score 0.
        self.assertEqual(choose_move(moves, 28)["key"], "tackle")

    def test_poisoned_lead_uses_the_antidote_before_the_fight(self):
        import tempfile
        from tools.harness.cerulean_journey import CeruleanJourney
        driver = CeruleanJourney.for_segment(
            None, tempfile.mkdtemp(), {"name": "brock-continue", "segment": "brock"})
        party = [{"hp": 32, "maxHP": 80, "species": "wartortle", "status": "poison"}]
        bag = {"antidote": 1, "potion": 6}
        driver.state = {"zone_id": "pokered:ROUTE_6", "session": {"party": {"active": 1}}}
        driver.party = lambda: party
        driver.quantity = lambda item: bag.get(item, 0)
        used = []

        def medicine(item):
            used.append(item)
            bag[item] -= 1
            if item == "antidote":
                party[0]["status"] = "none"
            elif item == "potion":
                party[0]["hp"] = min(party[0]["maxHP"], party[0]["hp"] + 20)

        driver.medicine = medicine
        driver.heal_here = lambda name: used.append("center")
        self.assertFalse(driver.prepare_lead())
        self.assertEqual(used, ["antidote", "potion", "potion"])
        self.assertEqual(party[0]["hp"], 72)
        self.assertEqual(party[0]["status"], "none")
        # No antidote, and HP is already at 70%. Poison still walks to Vermilion.
        party[0] = {"hp": 72, "maxHP": 80, "species": "wartortle", "status": "poison"}
        bag["antidote"] = 0
        used.clear()
        self.assertTrue(driver.prepare_lead())
        self.assertEqual(used, ["center"])

    def test_wounded_mt_moon_lead_detours_to_the_center(self):
        import tempfile
        from tools.harness.cerulean_journey import (
            CeruleanJourney, SegmentYield, first_fossil_text, floor_stairs, nearest_center_name,
        )
        self.assertEqual(nearest_center_name("pokered:MT_MOON_1F"), "MtMoonPokecenter")
        self.assertEqual(nearest_center_name("pokered:ROUTE_4"), "MtMoonPokecenter")
        self.assertEqual(nearest_center_name("pokered:CERULEAN_CITY"), "CeruleanPokecenter")
        self.assertEqual(nearest_center_name("pokered:ROUTE_5"), "CeruleanPokecenter")
        self.assertEqual(nearest_center_name("pokered:VERMILION_CITY"), "VermilionPokecenter")
        self.assertEqual(nearest_center_name("pokered:SS_ANNE_2F"), "VermilionPokecenter")
        self.assertEqual(nearest_center_name("pokered:DIGLETTS_CAVE"), "VermilionPokecenter")
        self.assertTrue(floor_stairs("pokered:MT_MOON_1F", "pokered:MT_MOON_B1F"))
        self.assertFalse(floor_stairs("pokered:MT_MOON_1F", "pokered:MT_MOON_POKECENTER"))
        self.assertEqual(first_fossil_text()["choice"], "dome")
        self.assertEqual(first_fossil_text()["text"], "DOME FOSSIL?")
        self.assertEqual(first_fossil_text()["source_line"], 3)
        driver = CeruleanJourney.for_segment(None, tempfile.mkdtemp(), {"name": "brock-continue", "segment": "brock"})
        driver.state = {"zone_id": "pokered:MT_MOON_1F", "player": {"x": 7, "y": 24}}
        driver.party = lambda: [{"hp": 13, "maxHP": 59, "species": "wartortle"}]
        driver.quantity = lambda item: 0
        healed = []
        driver.heal_here = lambda name: healed.append(name)
        self.assertTrue(driver.prepare_lead())
        self.assertEqual(healed, ["MtMoonPokecenter"])
        self.assertFalse(driver._healing)
        driver._healing = True
        healed.clear()
        self.assertFalse(driver.prepare_lead())
        self.assertEqual(healed, [])
        driver._healing = False
        driver.party = lambda: [{"hp": 59, "maxHP": 59, "species": "wartortle"}]
        self.assertFalse(driver.prepare_lead())
        stairs = []
        driver._route_blocks = {}
        driver.prepare_lead = lambda: stairs.append("center") or True
        driver.route_portal = lambda target, goal: (
            (7, 24), "warp", {"id": "stair"}, ("pokered:MT_MOON_B1F", (1, 1)))
        with self.assertRaises(SegmentYield):
            driver.travel("pokered:MT_MOON_B2F")
        self.assertEqual(stairs, ["center"])
        # A Center retreat that is already walking out climbs the stairs.
        warped = []
        driver._healing = True
        driver.state = {"zone_id": "pokered:MT_MOON_B2F", "player": {"x": 15, "y": 27}}
        driver.route_portal = lambda target, goal: (
            None if warped else ((15, 27), "warp", {"id": "up"}, ("pokered:MT_MOON_B1F", (1, 1))))
        driver.warp = lambda zone, event_id=None: warped.append(zone)
        driver.travel("pokered:MT_MOON_POKECENTER")
        self.assertEqual(warped, ["pokered:MT_MOON_B1F"])
        self.assertEqual(stairs, ["center"])

    def test_blackout_restarts_from_the_last_menu_save_and_does_not_save(self):
        import tempfile
        from tools.harness.brock_journey import BrockJourney, NaturalBlackout, PHASE_NAMES
        from tools.harness.protocol import ProtocolError
        from tools.harness.restarting import blackout_restart
        self.assertTrue(blackout_restart(NaturalBlackout("genuine blackout; explicit recovery required"), True))
        self.assertFalse(blackout_restart(ProtocolError("other"), True))
        with self.assertRaisesRegex(ProtocolError, "blackout wrote a save"):
            blackout_restart(NaturalBlackout("genuine blackout; explicit recovery required"), False)
        journey = BrockJourney(None, tempfile.mkdtemp(), {"segment": "brock", "max_steps": 10})
        journey._resume_at = PHASE_NAMES.index("moon-rocket")
        saved = []
        journey.save = lambda *args, **kwargs: saved.append("save")
        journey.write_receipt = lambda *args, **kwargs: saved.append("receipt")

        def fail(name):
            raise NaturalBlackout("genuine blackout; explicit recovery required")

        journey._run_phase = fail
        with self.assertRaises(NaturalBlackout):
            journey.segment_run(new_game=False, booted=True)
        self.assertEqual(saved, [])

    def test_b2f_stair_pocket_plans_the_rockets_on_the_other_side(self):
        import json
        from pathlib import Path
        from tools.harness.brock_journey import ProtocolError, SourceGeometry, plan_required_fights
        from tools.harness.cerulean_journey import CeruleanJourney
        repo = Path(__file__).resolve().parents[2]
        manifest = json.loads((repo / "Source/data/sourceMaps.json").read_text())
        compact = json.loads((repo / "Source/data/sourceMapCache/compact.json").read_text())
        models = {}
        for name, entry in manifest["maps"].items():
            raw = json.loads((repo / "Source" / entry["path"]).read_text())
            desc = compact["maps"][name]
            tiles = [[compact["tiles"][desc["palette"][int(row[x:x + 2], 16) - 1]]
                      for x in range(0, len(row), 2)] for row in desc["tile_rows"]]
            collision = [[1 if str(y * entry["width"] + x + 1) in desc["blocked"] else tile["collision"]
                          for x, tile in enumerate(row)] for y, row in enumerate(tiles)]
            events = {kind: [dict(event, x=event["x"] + entry["padding"]) for event in values]
                      for kind, values in raw["events"].items()}
            model = SourceGeometry(
                entry["id"], collision,
                [[tile["terrain"]["grass"] for tile in row] for row in tiles],
                [[tile["terrain"]["foot_tile"] for tile in row] for row in tiles],
                raw["directional_rules"]["ledges"], raw["directional_rules"]["forbidden_tile_pairs"], events)
            model.signs = {point for point in model.signs if model.collision[point[1]][point[0]]}
            model.source_data, model.descriptor = raw, desc
            inert = set(desc.get("non_triggering_warps", {}))
            model.warps.difference_update(
                (event["x"], event["y"]) for event in events["warps"] if event["id"] in inert)
            model.padding = entry["padding"]
            models[entry["id"]] = model
        export = json.loads((repo / "Source/dev/ceruleanJourney.json").read_text())
        b2f = models["pokered:MT_MOON_B2F"]
        here = [row for row in export["trainers"].values() if row.get("map_id") == b2f.name]
        beaten = {"pokered:MT_MOON_B2F:objects:3"}
        with self.assertRaisesRegex(ProtocolError, "no trainer opens a path to the required goal"):
            plan_required_fights(b2f, (15, 26), {(13, 8)}, here, beaten)
        defeated = {trainer_id for trainer_id in export["trainers"]
                    if trainer_id.startswith("pokered:MT_MOON_1F:") or trainer_id in beaten
                    or "ROUTE_3" in trainer_id}
        driver = CeruleanJourney.for_segment(None, __import__("tempfile").mkdtemp(),
                                             {"name": "brock-continue", "segment": "brock"})
        driver.models = models
        driver.map_manifest = manifest
        driver.doors = compact["door_tiles"]
        driver.source_trainers = export["trainers"]
        driver.state = {
            "zone_id": "pokered:MT_MOON_B2F",
            "player": {"x": 15, "y": 26, "facing": "up"},
            "npcs": [],
            "session": {"flags": {"trainers": {trainer_id: True for trainer_id in defeated}}},
        }
        self.assertEqual(driver._required_fights("pokered:MT_MOON_B2F", {(13, 8)}), [
            "pokered:MT_MOON_B2F:objects:4",
            "pokered:MT_MOON_B2F:objects:5",
            "pokered:MT_MOON_B2F:objects:2",
        ])

    def _kanto_models(self):
        import json
        from pathlib import Path
        from tools.harness.brock_journey import SourceGeometry
        repo = Path(__file__).resolve().parents[2]
        manifest = json.loads((repo / "Source/data/sourceMaps.json").read_text())
        compact = json.loads((repo / "Source/data/sourceMapCache/compact.json").read_text())
        models = {}
        for name, entry in manifest["maps"].items():
            raw = json.loads((repo / "Source" / entry["path"]).read_text())
            desc = compact["maps"][name]
            tiles = [[compact["tiles"][desc["palette"][int(row[x:x + 2], 16) - 1]]
                      for x in range(0, len(row), 2)] for row in desc["tile_rows"]]
            collision = [[1 if str(y * entry["width"] + x + 1) in desc["blocked"] else tile["collision"]
                          for x, tile in enumerate(row)] for y, row in enumerate(tiles)]
            events = {kind: [dict(event, x=event["x"] + entry["padding"]) for event in values]
                      for kind, values in raw["events"].items()}
            model = SourceGeometry(
                entry["id"], collision,
                [[tile["terrain"]["grass"] for tile in row] for row in tiles],
                [[tile["terrain"]["foot_tile"] for tile in row] for row in tiles],
                raw["directional_rules"]["ledges"], raw["directional_rules"]["forbidden_tile_pairs"], events)
            model.signs = {point for point in model.signs if model.collision[point[1]][point[0]]}
            model.source_data, model.descriptor = raw, desc
            inert = set(desc.get("non_triggering_warps", {}))
            model.warps.difference_update(
                (event["x"], event["y"]) for event in events["warps"] if event["id"] in inert)
            model.padding = entry["padding"]
            models[entry["id"]] = model
        return models, manifest, compact

    def test_diglett_cave_floor_is_the_encounter_lane(self):
        from tools.harness.brock_journey import ProtocolError, training_lane
        from tools.harness.cerulean_journey import indoor_encounter_map, indoor_floor_lane
        models, _manifest, _compact = self._kanto_models()
        cave = models["pokered:DIGLETTS_CAVE"]
        route = models["pokered:ROUTE_11"]
        self.assertTrue(indoor_encounter_map(cave))
        self.assertFalse(indoor_encounter_map(route))
        with self.assertRaisesRegex(ProtocolError, "no reachable reciprocal source grass lane"):
            training_lane(cave, (37, 31), set())
        lane = indoor_floor_lane(cave, (37, 31), set())
        self.assertTrue(lane[0] not in cave.warps and lane[1] not in cave.warps)
        self.assertGreater(min(lane[0][0], lane[1][0]), 20)
        self.assertNotIn((5, 5), lane)
        self.assertNotIn((37, 31), lane)

    def test_diglett_cave_reaches_the_gym_through_the_cut_tree(self):
        import json
        import tempfile
        from pathlib import Path
        from tools.harness.brock_journey import ProtocolError
        from tools.harness.cerulean_journey import CeruleanJourney
        repo = Path(__file__).resolve().parents[2]
        models, manifest, compact = self._kanto_models()
        vermilion = json.loads((repo / "Source/dev/vermilionJourney.json").read_text())
        journey = CeruleanJourney.for_segment(
            None, tempfile.mkdtemp(), {"name": "brock-continue", "segment": "brock"})
        journey.models = models
        journey.map_manifest = manifest
        journey.doors = compact["door_tiles"]
        journey.source_trainers = {}
        journey.vermilion = vermilion
        journey.state = {
            "zone_id": "pokered:DIGLETTS_CAVE",
            "player": {"x": 36, "y": 31, "facing": "down"},
            "npcs": [],
            "session": {"flags": {"trainers": {}, "quest": {}}},
        }
        city, cell = journey._vermilion_tree_cell()
        self.assertEqual(cell, (15, 18))
        self.assertEqual(city.collision[cell[1]][cell[0]], 1)
        with self.assertRaisesRegex(ProtocolError, "no bounded staged source route"):
            journey.route_portal("pokered:VERMILION_GYM")
        center = journey.route_portal("pokered:VERMILION_POKECENTER")
        self.assertEqual(center[0], (37, 31))
        self.assertIn("pokered:DIGLETTS_CAVE_ROUTE_11", journey._route_zones)
        self.assertNotIn("pokered:DIGLETTS_CAVE_ROUTE_2", journey._route_zones)
        self.assertTrue(journey._vermilion_tree_gap("pokered:VERMILION_GYM"))
        self.assertFalse(journey._vermilion_tree_gap("pokered:VERMILION_POKECENTER"))
        self.assertEqual(city.collision[cell[1]][cell[0]], 1)
        self.assertEqual(journey._required_fights("pokered:VERMILION_GYM"), [])
        self.assertEqual(city.collision[cell[1]][cell[0]], 1)
        city.collision[cell[1]][cell[0]] = 0
        portal = journey.route_portal("pokered:VERMILION_GYM")
        self.assertEqual(portal[0], (37, 31))
        self.assertEqual(portal[3][0], "pokered:DIGLETTS_CAVE_ROUTE_11")
        self.assertIn("pokered:VERMILION_GYM", journey._route_zones)
        self.assertNotIn("pokered:DIGLETTS_CAVE_ROUTE_2", journey._route_zones)
        self.assertNotIn("pokered:ROUTE_2", journey._route_zones)

    def test_trash_can_waits_until_the_hidden_dispatch_is_visible(self):
        from tools.harness.brock_journey import ProtocolError
        from tools.harness.cerulean_journey import CeruleanJourney
        can_id = "pokered:VERMILION_GYM:hidden_events:4"

        def journey():
            driver = CeruleanJourney.__new__(CeruleanJourney)
            driver.state = {
                "root": "overworld",
                "event": {"id": "none"},
                "player": {"x": 2, "y": 6, "facing": "left"},
            }
            driver.model = lambda: type("Model", (), {
                "padding": 1,
                "approaches": lambda self, point: {(2, 6)},
            })()
            driver.navigate = lambda goals: None
            driver.face = lambda direction: None
            driver.drain = lambda: drained.append(driver.state["event"]["id"])
            return driver

        drained = []
        opened = journey()

        def send_late(*commands):
            if commands == ("wait 2",):
                opened.state = {
                    "root": "dialog",
                    "event": {"id": can_id, "phase": "dialog"},
                    "player": opened.state["player"],
                }
            return opened.state

        opened.send = send_late
        opened._inspect_can({"id": can_id, "index": 0, "x": 1, "y": 7})
        self.assertEqual(drained, [can_id])

        drained.clear()
        wrong = journey()

        def send_wrong(*commands):
            if commands[:1] == ("press a",):
                wrong.state = {
                    "root": "dialog",
                    "event": {"id": "pokered:VERMILION_GYM:objects:2"},
                    "player": wrong.state["player"],
                }
            return wrong.state

        wrong.send = send_wrong
        with self.assertRaisesRegex(ProtocolError, "actual hidden can dispatch differs"):
            wrong._inspect_can({"id": can_id, "index": 0, "x": 1, "y": 7})
        self.assertEqual(drained, [])

    def test_surge_slice_saves_inside_the_gym_and_at_the_center(self):
        from unittest.mock import patch
        from tools.harness.brock_journey import SegmentYield
        from tools.harness.cerulean_journey import CeruleanJourney

        def driver():
            journey = CeruleanJourney.__new__(CeruleanJourney)
            journey.config = {"segment": "brock"}
            journey.state = {"zone_id": "pokered:VERMILION_GYM"}
            journey.zone = lambda name: "pokered:VERMILION_GYM" if name == "VermilionGym" else name
            return journey

        opened = driver()
        calls = {"locks": 0, "path": 0, "apply": 0}
        opened.flag = lambda name: calls["locks"] > 0 if name == "EVENT_2ND_LOCK_OPENED" else False

        def locks():
            calls["locks"] += 1

        opened._open_surge_locks = locks
        opened._clear_path = lambda name: calls.__setitem__("path", calls["path"] + 1)
        opened._apply_vermilion_world = lambda value=None: calls.__setitem__("apply", calls["apply"] + 1)
        with self.assertRaises(SegmentYield):
            opened._enter_surge_gym()
        self.assertEqual((calls["locks"], calls["path"]), (1, 0))
        opened._enter_surge_gym()
        self.assertEqual((calls["locks"], calls["apply"]), (1, 1))

        outside = driver()
        outside.state = {"zone_id": "pokered:VERMILION_POKECENTER"}
        outside.flag = lambda name: name == "EVENT_2ND_LOCK_OPENED"
        walked = []
        outside._clear_path = lambda name: walked.append(name)
        outside._apply_vermilion_world = lambda value=None: None
        with self.assertRaises(SegmentYield):
            outside._enter_surge_gym()
        self.assertEqual(walked, ["VermilionGym"])

        healing = driver()
        healing._ensure_vermilion = lambda: None
        entered = []
        healing._enter_surge_gym = lambda: entered.append("gym")
        healing.defeated = lambda trainer: False
        healing._surge_goals = lambda: set()
        healing._required_fights = lambda *args: []
        member = {"species": "diglett", "hp": 22, "maxHP": 34, "status": None, "pp": 4, "maxPP": 10}
        healing.party = lambda: [member]
        healed = []

        def heal(name):
            healed.append(name)
            member["hp"] = member["maxHP"]
            member["pp"] = member["maxPP"]

        healing.heal_here = heal
        healing._lead_species = lambda species: member
        healing.fight = lambda trainer: (_ for _ in ()).throw(AssertionError("battle started"))
        with patch("tools.harness.cerulean_journey.party_surge_plan",
                   return_value={"ready": True, "lead": "diglett"}):
            with self.assertRaises(SegmentYield):
                healing._phase_surge()
        self.assertEqual(entered, ["gym"])
        self.assertEqual(healed, ["VermilionPokecenter"])

    def _thunder_party(self):
        """Vermilion Gym menu save. Diglett leads. Do not grind him for Erika."""
        def mon(species, level, nature, ivs, evs, moves):
            return {
                "species": species, "level": level, "nature_id": nature, "moves": moves,
                "individuals": {"ivs": ivs, "evs": evs},
            }
        return [
            mon("diglett", 22, 0,
                {"hp": 4, "atk": 28, "def": 23, "spa": 2, "spd": 25, "spe": 28},
                {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 24},
                ["scratch", "growl", "dig"]),
            mon("rattata", 10, 11,
                {"hp": 16, "atk": 4, "def": 16, "spa": 18, "spd": 11, "spe": 23},
                {"hp": 0, "atk": 0, "def": 0, "spa": 1, "spd": 0, "spe": 4},
                ["tackle", "tailWhip", "quickAttack"]),
            mon("bellsprout", 13, 22,
                {"hp": 12, "atk": 26, "def": 29, "spa": 24, "spd": 27, "spe": 29},
                {"hp": 1, "atk": 1, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                ["vineWhip", "growth", "wrap", "cut"]),
            mon("wartortle", 30, 22,
                {"hp": 22, "atk": 9, "def": 24, "spa": 16, "spd": 7, "spe": 25},
                {"hp": 40, "atk": 57, "def": 74, "spa": 12, "spd": 3, "spe": 79},
                ["tackle", "bite", "bubble", "waterGun"]),
        ]

    def test_thunder_party_needs_ice_beam_and_level_36(self):
        from tools.harness.cerulean_journey import (
            ERIKA_NOTES, ERIKA_TRAINERS, SPECIES_BASES, _erika_taught, _line_at, calc_stats,
            party_erika_plan,
        )
        party = self._thunder_party()
        wartortle = party[3]
        stats = wartortle["individuals"]
        self.assertEqual(
            calc_stats(SPECIES_BASES["wartortle"], 30, stats["ivs"], stats["evs"], 22)["maxHP"], 85)
        taught, replaced = _erika_taught(wartortle, 30)
        self.assertEqual(replaced, "tackle")
        self.assertEqual(taught["moves"], ["iceBeam", "bite", "bubble", "waterGun"])
        early = _line_at(taught, 30, trainers=ERIKA_TRAINERS, assume_hit=True)
        self.assertFalse(early["ready"])
        self.assertEqual(early["minimum_rate"], 0.0)
        by_name = {battle["name"]: battle for battle in early["battles"]}
        self.assertEqual(by_name["erika"]["minimum_rate"], 0.0)
        self.assertTrue(all(by_name[name]["minimum_rate"] == 1.0
                            for name in ("lass", "beauty", "jr", "beauty-2", "lass-2", "beauty-3", "cooltrainer")))
        plan = party_erika_plan(party)
        self.assertFalse(plan["ready"])
        self.assertEqual(plan["lead"], "wartortle")
        self.assertEqual(plan["level"], 36)
        self.assertEqual(plan["minimum_rate"], 1.0)
        self.assertEqual(plan["grind_species"], "wartortle")
        self.assertEqual(plan["grind_level"], 36)
        self.assertEqual(plan["teach"], "iceBeam")
        self.assertEqual(plan["replace"], "tackle")
        self.assertNotIn("catch", plan)
        for key, text in ERIKA_NOTES.items():
            self.assertEqual(plan[key], text)
        self.assertTrue(all(line["minimum_rate"] == 0.0 and not line["ready"] for line in plan["lines"]))
        erika = {battle["name"]: battle for battle in plan["battles"]}["erika"]
        foes = {row["species"]: row for row in erika["foes"]}
        self.assertEqual(foes["victreebel"]["player_damage"], [88, 104])
        self.assertEqual(foes["victreebel"]["foe_damage"], [32, 38])
        self.assertEqual(foes["victreebel"]["chosen_move"], "razorLeaf")
        self.assertEqual(foes["tangela"]["chosen_move"], "bind")
        self.assertEqual(foes["tangela"]["foe_damage"], [2, 3])
        self.assertEqual(foes["vileplume"]["chosen_move"], "petalDance")
        self.assertEqual(foes["vileplume"]["foe_damage"], [60, 72])
        self.assertTrue(all(row["assumes_hit"] for row in foes.values()))

    def test_hm05_is_not_cheap_for_four_pokemon(self):
        import json
        from pathlib import Path
        from tools.harness.brock_journey import ProtocolError
        from tools.harness.cerulean_journey import CeruleanJourney, flash_plan, hm05_threshold
        export = json.loads((Path(__file__).resolve().parents[2] / "Source/dev/vermilionJourney.json").read_text())
        self.assertEqual(hm05_threshold(export), 10)
        plan = flash_plan(0, 4, 10)
        self.assertFalse(plan["cheap"])
        self.assertFalse(plan["use_flash"])
        self.assertFalse(plan["walk_route2"])
        cheap = flash_plan(0, 10, 10)
        self.assertTrue(cheap["walk_route2"])
        self.assertFalse(cheap["use_flash"])
        driver = CeruleanJourney.__new__(CeruleanJourney)
        driver.vermilion = export
        driver.summary = {}
        driver.client = None
        driver.party = lambda: [{"species": "species-%d" % index} for index in range(10)]
        driver.quantity = lambda item: 0
        with self.assertRaisesRegex(ProtocolError, "HM05 is cheap enough to leave the east road"):
            driver._note_flash()

    def test_east_road_skips_saffron_and_cuts_the_gym_tree(self):
        import json
        from pathlib import Path
        from tools.harness.brock_journey import SegmentYield
        from tools.harness.cerulean_journey import (
            CELADON_SIDE, EAST_CORRIDOR, CeruleanJourney, east_trainer_row, east_zone_overlap,
            nearest_center_name,
        )
        self.assertEqual(east_zone_overlap(), set())
        self.assertEqual(nearest_center_name("pokered:ROUTE_9"), "RockTunnelPokecenter")
        self.assertEqual(nearest_center_name("pokered:ROUTE_8"), "LavenderPokecenter")
        self.assertEqual(nearest_center_name("pokered:CELADON_CITY"), "CeladonPokecenter")
        self.assertIn("pokered:CELADON_GYM", CELADON_SIDE)
        repo = Path(__file__).resolve().parents[2]
        package = json.loads((repo / "Source/data/contentCache/package-1-trainers-trainers.json").read_text())
        digest = package["records"]["pokered:CELADON_GYM:objects:1"]
        raw = (repo / "Source/data/contentCache/chunks-v2" / digest[:2] / (digest + ".json")).read_bytes()
        row = east_trainer_row("pokered:CELADON_GYM:objects:1", digest, raw, digest)
        self.assertEqual([mon["species"] for mon in row["party"]], ["victreebel", "tangela", "vileplume"])
        self.assertEqual(row["payout"], 2871)
        self.assertTrue(row["talk_only"])
        with self.assertRaisesRegex(Exception, "chunk hash differs"):
            east_trainer_row("pokered:CELADON_GYM:objects:1", digest, raw, "0" * 64)
        models, manifest, compact = self._kanto_models()

        def beside(model, cell):
            x, y = cell
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                point = (x + dx, y + dy)
                if model.inside(point) and not model.collision[point[1]][point[0]] and point not in model.warps:
                    return point
            raise AssertionError(cell)

        def driver(zone, point):
            journey = CeruleanJourney.for_segment(
                None, __import__("tempfile").mkdtemp(), {"name": "brock-continue", "segment": "brock"})
            journey.models = models
            journey.map_manifest = manifest
            journey.doors = compact["door_tiles"]
            journey.source_trainers = {}
            journey._celadon_ready = True
            journey._thirsty_gates = True
            journey.field_moves = json.loads((repo / "Source/data/fieldMoves.json").read_text())
            journey._bind_east_sites()
            journey.state = {
                "zone_id": zone,
                "player": {"x": point[0], "y": point[1], "facing": "down"},
                "npcs": [],
                "session": {"flags": {"trainers": {}, "quest": {}}},
            }
            return journey

        route8 = models["pokered:ROUTE_8"]
        entrance = next(event for event in route8.events["warps"] if event["source_index"] == 5)
        walking = driver("pokered:ROUTE_8", beside(route8, (entrance["x"], entrance["y"])))
        walking.route_portal("pokered:CELADON_POKECENTER")
        zones = walking._route_zones
        self.assertIn("pokered:UNDERGROUND_PATH_WEST_EAST", zones)
        self.assertNotIn("pokered:SAFFRON_CITY", zones)
        self.assertFalse(any(zone.endswith("_GATE") for zone in zones))
        mart = models["pokered:CELADON_MART_1F"]
        stair = next(event for event in mart.events["warps"] if event["source_index"] == 5)
        roof = driver("pokered:CELADON_MART_1F", beside(mart, (stair["x"], stair["y"])))
        roof.route_portal("pokered:CELADON_MART_ROOF")
        self.assertIn("pokered:CELADON_MART_5F", roof._route_zones)
        self.assertNotIn("pokered:CELADON_MART_ELEVATOR", roof._route_zones)
        city = models["pokered:CELADON_CITY"]
        center = next(event for event in city.events["warps"] if event["source_index"] == 6)
        gym = driver("pokered:CELADON_CITY", beside(city, (center["x"], center["y"])))
        tree = next(site for site in gym._east_sites()
                    if site["zone_id"] == "pokered:CELADON_CITY" and (site["tx"], site["ty"]) == (35, 32))
        self.assertFalse(gym._site_is_open(tree))
        needed = gym._east_needed_sites("pokered:CELADON_GYM")
        self.assertEqual([(site["zone_id"], site["tx"], site["ty"]) for site in needed],
                         [("pokered:CELADON_CITY", 35, 32)])
        self.assertFalse(gym._site_is_open(tree))
        self.assertEqual(city.collision[tree["target"][1]][tree["target"][0]], 1)
        # Each gym tree reaches Erika, so a one-at-a-time close reports that
        # none is required. The door save then has no path. The open route
        # steps on the south tree only.
        door = driver("pokered:CELADON_GYM", (5, 17))
        gym_cache = repo / "Source/data/contentCache"
        gym_rows = {}
        for index in range(1, 8):
            package = gym_cache / ("package-%d-trainers-trainers.json" % index)
            if not package.is_file():
                continue
            for trainer_id, digest in json.loads(package.read_text())["records"].items():
                if not trainer_id.startswith("pokered:CELADON_GYM:"):
                    continue
                raw = (gym_cache / "chunks-v2" / digest[:2] / (digest + ".json")).read_bytes()
                gym_rows[trainer_id] = east_trainer_row(trainer_id, digest, raw, digest)
        door.source_trainers = gym_rows
        door.state["npcs"] = [
            {"x": event["x"], "y": event["y"]}
            for event in models["pokered:CELADON_GYM"].events["objects"]
        ]
        goals = door._erika_goals()
        self.assertEqual([(site["zone_id"], site["tx"], site["ty"])
                          for site in door._east_needed_sites("pokered:CELADON_GYM", goals)],
                         [("pokered:CELADON_GYM", 5, 7)])
        self.assertEqual(door._required_fights("pokered:CELADON_GYM", goals), [
            "pokered:CELADON_GYM:objects:2",
            "pokered:CELADON_GYM:objects:3",
            "pokered:CELADON_GYM:objects:5",
            "pokered:CELADON_GYM:objects:8",
        ])
        self.assertFalse(any(door._site_is_open(site) for site in door._east_sites()
                             if site["zone_id"] == "pokered:CELADON_GYM"))
        # North of the wall, the sight-free route still names the south tree.
        # The Cooltrainer closes that gap. The left tree is the exit.
        north = driver("pokered:CELADON_GYM", (4, 4))
        north.source_trainers = gym_rows
        north.state["npcs"] = door.state["npcs"]
        for index in (2, 3, 5, 7):
            north.state["session"]["flags"]["trainers"][
                "pokered:CELADON_GYM:objects:%d" % index] = True
        north._block_trainers()
        center_needed = north._east_needed_sites("pokered:CELADON_POKECENTER")
        self.assertEqual([(site["zone_id"], site["tx"], site["ty"]) for site in center_needed],
                         [("pokered:CELADON_CITY", 35, 32), ("pokered:CELADON_GYM", 5, 7)])
        chosen = north._cut_site_for_walk(center_needed, "pokered:CELADON_POKECENTER", None)
        self.assertEqual((chosen["zone_id"], chosen["tx"], chosen["ty"]),
                         ("pokered:CELADON_GYM", 2, 4))
        self.assertFalse(any(north._site_is_open(site) for site in north._east_sites()
                             if site["zone_id"] == "pokered:CELADON_GYM"
                             or (site["tx"], site["ty"]) == (35, 32)))
        # One step west of that tree, the door is already open. The south
        # tree is only on the all-open shortcut, and its far tile is sight.
        past = driver("pokered:CELADON_GYM", (2, 4))
        past.source_trainers = gym_rows
        past.state["npcs"] = door.state["npcs"]
        past.state["session"]["flags"]["trainers"] = dict(
            north.state["session"]["flags"]["trainers"])
        past._block_trainers()
        past_needed = past._east_needed_sites("pokered:CELADON_POKECENTER")
        past_cut = past._cut_site_for_walk(past_needed, "pokered:CELADON_POKECENTER", None)
        self.assertEqual((past_cut["zone_id"], past_cut["tx"], past_cut["ty"]),
                         ("pokered:CELADON_CITY", 35, 32))
        tunnel = models["pokered:ROCK_TUNNEL_B1F"]
        warps = {event["source_index"]: (event["x"], event["y"]) for event in tunnel.events["warps"]}
        north = driver("pokered:ROCK_TUNNEL_B1F", warps[1])
        self.assertEqual(north._b1f_warp(), 2)
        south = driver("pokered:ROCK_TUNNEL_B1F", warps[3])
        self.assertEqual(south._b1f_warp(), 4)
        floor = models["pokered:ROCK_TUNNEL_1F"]
        floor_warps = {event["source_index"]: (event["x"], event["y"]) for event in floor.events["warps"]}
        for index, choice in ((1, 5), (5, 5), (6, 7), (7, 7), (3, 3), (8, 3)):
            stood = driver("pokered:ROCK_TUNNEL_1F", floor_warps[index])
            self.assertEqual(stood._tunnel_1f_choice(), choice)
        tunnel_cache = repo / "Source/data/contentCache"
        tunnel_roster = {}
        for index in range(1, 8):
            package = tunnel_cache / ("package-%d-trainers-trainers.json" % index)
            if not package.is_file():
                continue
            for trainer_id, digest in json.loads(package.read_text())["records"].items():
                if not trainer_id.startswith("pokered:ROCK_TUNNEL_1F:"):
                    continue
                raw = (tunnel_cache / "chunks-v2" / digest[:2] / (digest + ".json")).read_bytes()
                tunnel_roster[trainer_id] = east_trainer_row(trainer_id, digest, raw, digest)
        blocked = driver("pokered:ROCK_TUNNEL_1F", floor_warps[8])
        blocked.source_trainers = tunnel_roster
        blocked.state["session"]["flags"]["trainers"]["pokered:ROCK_TUNNEL_1F:objects:4"] = True
        blocked._block_trainers()
        self.assertIsNone(blocked._tunnel_1f_choice())
        self.assertEqual(blocked._tunnel_1f_blocked()[:3], [
            "pokered:ROCK_TUNNEL_1F:objects:5",
            "pokered:ROCK_TUNNEL_1F:objects:7",
            "pokered:ROCK_TUNNEL_1F:objects:6",
        ])
        route10 = models["pokered:ROUTE_10"]
        south_exit = next(event for event in route10.events["warps"] if event["source_index"] == 3)
        south_road = driver("pokered:ROUTE_10", (south_exit["x"], south_exit["y"]))
        self.assertTrue(south_road._on_route10_south())
        center_model = models["pokered:ROCK_TUNNEL_POKECENTER"]
        center_door = next(event for event in center_model.events["warps"] if event["source_index"] == 1)
        tunnel_door = next(event for event in route10.events["warps"] if event["source_index"] == 2)
        at_center = driver("pokered:ROCK_TUNNEL_POKECENTER", (center_door["x"], center_door["y"]))
        at_center.route_portal("pokered:ROUTE_10", {(tunnel_door["x"], tunnel_door["y"])})
        self.assertIn("pokered:ROUTE_10", at_center._route_zones)
        gym_door = driver("pokered:VERMILION_GYM", (5, 1))
        gym_door.vermilion = json.loads((repo / "Source/dev/vermilionJourney.json").read_text())
        self.assertTrue(gym_door._vermilion_tree_gap("pokered:ROCK_TUNNEL_POKECENTER"))
        tree_model, tree_cell = gym_door._vermilion_tree_cell()
        tree_model.collision[tree_cell[1]][tree_cell[0]] = 0
        route9 = gym_door._east_needed_sites("pokered:ROCK_TUNNEL_POKECENTER")
        self.assertEqual([(site["zone_id"], site["tx"], site["ty"]) for site in route9],
                         [("pokered:ROUTE_9", 5, 8)])
        self.assertIn("pokered:ROCK_TUNNEL_POKECENTER", gym_door._route_zones)
        self.assertTrue(gym_door._route_zones <= EAST_CORRIDOR)
        self.assertNotIn("pokered:SS_ANNE_1F", gym_door._route_zones)
        roster = {}
        cache = repo / "Source/data/contentCache"
        wanted = {"pokered:ROUTE_6", "pokered:ROUTE_9", "pokered:ROUTE_10", "pokered:CERULEAN_CITY",
                  "pokered:VERMILION_CITY"}
        for index in range(1, 8):
            package = cache / ("package-%d-trainers-trainers.json" % index)
            if not package.is_file():
                continue
            for trainer_id, digest in json.loads(package.read_text())["records"].items():
                if trainer_id.rsplit(":objects:", 1)[0] not in wanted:
                    continue
                raw = (cache / "chunks-v2" / digest[:2] / (digest + ".json")).read_bytes()
                roster[trainer_id] = east_trainer_row(trainer_id, digest, raw, digest)
        gym_door.source_trainers = roster
        self.assertEqual(gym_door._required_fights("pokered:ROCK_TUNNEL_POKECENTER"), [
            "pokered:ROUTE_6:objects:4",
            "pokered:ROUTE_6:objects:5",
            "pokered:ROUTE_9:objects:1",
            "pokered:ROUTE_9:objects:5",
            "pokered:ROUTE_9:objects:2",
            "pokered:ROUTE_9:objects:9",
        ])
        city_model, city_cell = gym_door._vermilion_tree_cell()
        city_model.collision[city_cell[1]][city_cell[0]] = 1
        opened = [row[:] for row in city_model.collision]
        opened[city_cell[1]][city_cell[0]] = 0

        resumed = driver("pokered:VERMILION_CITY", (15, 19))
        resumed.vermilion = gym_door.vermilion
        resumed.client = object()
        resumed.observe = lambda _name: {"zone_id": "pokered:VERMILION_CITY", "collision": opened}
        self.assertFalse(resumed._vermilion_tree_gap("pokered:ROCK_TUNNEL_POKECENTER"))
        self.assertTrue(resumed._vermilion_tree_open)
        tree_model.collision[tree_cell[1]][tree_cell[0]] = 1
        opener = CeruleanJourney.__new__(CeruleanJourney)
        opener.config = {"segment": "brock"}
        opener._celadon_ready = True
        opener._cutting_tree = False
        site = {"zone_id": "pokered:CELADON_CITY", "target": (1, 1)}
        opener._east_needed_sites = lambda *args: [site]
        cut = []
        opener._cut_east_site = lambda chosen: cut.append(chosen)
        opener._step_beyond_cut = lambda cell: None
        with self.assertRaises(SegmentYield):
            opener._open_east_tree_toward("pokered:CELADON_GYM")
        self.assertEqual(cut, [site])
        # The walk can cut a later tree. The step has to use that tree, not
        # the earlier city cell, which is outside the gym.
        picked = {"zone_id": "pokered:CELADON_GYM", "target": (3, 4)}
        other = {"zone_id": "pokered:CELADON_CITY", "target": (36, 32)}
        walker = CeruleanJourney.__new__(CeruleanJourney)
        walker.config = {"segment": "brock"}
        walker._celadon_ready = True
        walker._cutting_tree = False
        walker._east_needed_sites = lambda *args: [other, picked]
        walker._cut_site_for_walk = lambda needed, target, goal: picked
        chosen = []
        stepped = []
        walker._cut_east_site = lambda item: chosen.append(item)
        walker._step_beyond_cut = lambda cell: stepped.append(cell)
        with self.assertRaises(SegmentYield):
            walker._open_east_tree_toward("pokered:CELADON_POKECENTER")
        self.assertEqual(chosen, [picked])
        self.assertEqual(stepped, [(3, 4)])
        lead = CeruleanJourney.__new__(CeruleanJourney)
        lead._celadon_ready = True
        roster = [
            {"species": "diglett", "hp": 37},
            {"species": "wartortle", "hp": 85},
        ]
        lead.party = lambda: roster
        swapped = []
        lead._lead_species = lambda species: swapped.append(species)
        lead._lead_past_surge()
        self.assertEqual(swapped, ["wartortle"])
        roster[:] = [{"species": "wartortle", "hp": 85}]
        lead._lead_past_surge()
        self.assertEqual(swapped, ["wartortle"])
        lead._celadon_ready = False
        roster[:] = [
            {"species": "diglett", "hp": 37},
            {"species": "wartortle", "hp": 85},
        ]
        lead._lead_past_surge()
        self.assertEqual(swapped, ["wartortle"])
        from tools.harness.brock_journey import ProtocolError
        blocked = CeruleanJourney.__new__(CeruleanJourney)
        blocked.config = {"segment": "brock"}
        blocked._healing = False
        blocked._celadon_ready = True

        def no_center():
            raise ProtocolError("no bounded staged source route to ('pokered:CELADON_POKECENTER', None)")

        blocked._reachable_center_name = no_center
        blocked.party = lambda: [{"species": "wartortle", "hp": 38, "maxHP": 85, "status": "paralyze"}]
        blocked.quantity = lambda _item: 0
        blocked.state = {"session": {"party": {"active": 1}}}
        self.assertFalse(blocked.prepare_lead())
        rested = CeruleanJourney.__new__(CeruleanJourney)
        rested.config = {"segment": "brock"}
        rested._healing = False
        rested.state = {"session": {"party": {"active": 1}}}
        rested.party = lambda: [{"species": "wartortle", "hp": 51, "maxHP": 87, "status": "none"}]
        rested._reachable_center_name = lambda: "RockTunnelPokecenter"
        healed = []
        rested.heal_here = lambda name: healed.append(name)
        with self.assertRaises(SegmentYield):
            rested._rest_tunnel_lead()
        self.assertEqual(healed, ["RockTunnelPokecenter"])
        rested.party = lambda: [{"species": "wartortle", "hp": 87, "maxHP": 87, "status": "none"}]
        rested._rest_tunnel_lead()
        self.assertEqual(healed, ["RockTunnelPokecenter"])
        from tools.harness.cerulean_journey import GRASS_WALL, party_erika_plan, party_tunnel_grass_plan

        def bird(species, level):
            zeros = {key: 0 for key in ("hp", "atk", "def", "spa", "spd", "spe")}
            return {
                "species": species, "level": level, "nature_id": 0,
                "moves": ["peck", "growl", "leer", "furyAttack"],
                "individuals": {"ivs": {key: 15 for key in zeros}, "evs": dict(zeros)},
            }

        thunder = self._thunder_party()
        caught = party_tunnel_grass_plan(thunder)
        self.assertFalse(caught["ready"])
        self.assertEqual(caught["catch"], "spearow")
        self.assertIsNone(caught["lead"])
        grown = party_tunnel_grass_plan(thunder + [bird("spearow", 19)])
        self.assertFalse(grown["ready"])
        self.assertEqual(grown["reason"], "short fight")
        fearow = party_tunnel_grass_plan([bird("fearow", 20)])
        self.assertTrue(fearow["ready"])
        self.assertEqual(fearow["lead"], "fearow")
        self.assertEqual(fearow["attacks"], [3, 3])
        self.assertEqual(fearow["hp_left"], [53, 59])
        evolved = party_tunnel_grass_plan([bird("spearow", 20)])
        self.assertTrue(evolved["ready"])
        self.assertEqual(evolved["projected"], "fearow")
        self.assertEqual(evolved["attacks"], [3, 3])
        erika = party_erika_plan(thunder + [bird("fearow", 20)])
        self.assertEqual(erika["lead"], "wartortle")
        self.assertEqual(erika["level"], 36)
        self.assertEqual(erika["teach"], "iceBeam")
        counter = CeruleanJourney.__new__(CeruleanJourney)
        counter.config = {"segment": "brock"}
        counter.summary = {}
        counter.defeated = lambda trainer: False
        counter.state = {"zone_id": "pokered:ROCK_TUNNEL_1F"}
        counter.zone = lambda name: {
            "RockTunnel1F": "pokered:ROCK_TUNNEL_1F",
            "RockTunnelB1F": "pokered:ROCK_TUNNEL_B1F",
        }[name]
        counter.party = lambda: [bird("fearow", 20)]
        walked = []
        counter._walk_to_warp = lambda *args: walked.append(args)
        counter._prepare_tunnel_counter()
        self.assertEqual(walked, [])
        self.assertTrue(counter.summary["tunnel_grass"]["ready"])
        counter.party = lambda: thunder
        counter.state = {"zone_id": "pokered:ROCK_TUNNEL_B1F"}
        counter._block_trainers = lambda *args, **kwargs: None
        with self.assertRaises(SegmentYield):
            counter._prepare_tunnel_counter()
        self.assertEqual(walked, [("RockTunnelB1F", 1, "RockTunnel1F")])
        swapped = []
        counter.party = lambda: thunder + [bird("fearow", 20)]
        counter._lead_species = lambda species: swapped.append(species)
        self.assertIsNone(counter._face_grass_wall("pokered:ROCK_TUNNEL_1F:objects:4"))
        self.assertEqual(swapped, [])
        counter._face_grass_wall(GRASS_WALL)
        self.assertEqual(swapped, ["fearow"])
        counter.party = lambda: thunder
        with self.assertRaisesRegex(ProtocolError, "not a short fight"):
            counter._face_grass_wall(GRASS_WALL)
        from tools.harness.cerulean_journey import tunnel_voltorb_cover
        roster = [
            {"species": "spearow", "hp": 39},
            {"species": "wartortle", "hp": 87},
        ]
        self.assertEqual(tunnel_voltorb_cover(roster, 1), 2)
        self.assertIsNone(tunnel_voltorb_cover(roster, 2))
        self.assertIsNone(tunnel_voltorb_cover(
            [{"species": "spearow", "hp": 39}, {"species": "wartortle", "hp": 0}], 1))
        cover = CeruleanJourney.__new__(CeruleanJourney)
        cover.training_mode = "train"
        cover._flee_species = frozenset(("voltorb",))
        cover.party = lambda: roster
        cover.state = {"session": {"party": {"active": 1}}}
        switched = []
        cover.battle_switch = lambda index, options, reason: switched.append((index, reason)) or True
        cover.flee = lambda: (_ for _ in ()).throw(AssertionError("voltorb run"))
        battle = {"trainerName": None, "enemy": {"species": "voltorb"}}
        self.assertTrue(cover.battle_preparation_action(battle, ["FIGHT", "POKEMON"]))
        self.assertEqual(switched, [(2, "voltorb-cover")])
        cover.state = {"session": {"party": {"active": 2}}}
        self.assertFalse(cover.battle_preparation_action(battle, ["FIGHT", "POKEMON"]))
        self.assertEqual(switched, [(2, "voltorb-cover")])
        grass = CeruleanJourney.__new__(CeruleanJourney)
        grass.summary = {"training": []}
        grass.config = {}
        grass._block_trainers = lambda *args, **kwargs: None
        seen = []

        def done():
            seen.append(grass._suppress_medicine)
            return True

        grass._grass_until(done, capture=False, medicine=True, heal_any=True)
        self.assertEqual(seen, [False])
        grass._grass_until(done, capture=False)
        self.assertEqual(seen, [False, True])

    def test_erika_phase_saves_at_the_door_before_the_battle(self):
        from tools.harness.brock_journey import SegmentYield
        from tools.harness.cerulean_journey import CeruleanJourney
        outside = CeruleanJourney.__new__(CeruleanJourney)
        outside.config = {"segment": "brock"}
        outside.state = {"zone_id": "pokered:CELADON_CITY"}
        outside.zone = lambda name: "pokered:CELADON_GYM" if name == "CeladonGym" else "pokered:CELADON_CITY"
        outside._ensure_celadon = lambda: None
        outside.defeated = lambda trainer: False
        outside.prepare_lead = lambda: False
        outside._healing = False
        outside.party = lambda: [{"pp": {"iceBeam": 10}, "maxPP": {"iceBeam": 10}}]
        walked = []
        outside._clear_path = lambda name: walked.append(name)
        outside.fight = lambda trainer: (_ for _ in ()).throw(AssertionError("battle started"))
        with self.assertRaises(SegmentYield):
            outside._phase_erika()
        self.assertEqual(walked, ["CeladonGym"])
        hurt = CeruleanJourney.__new__(CeruleanJourney)
        hurt.config = {"segment": "brock"}
        hurt.state = {"zone_id": "pokered:CELADON_CITY"}
        hurt.zone = outside.zone
        hurt._ensure_celadon = lambda: None
        hurt.defeated = lambda trainer: False
        hurt.prepare_lead = lambda: True
        returned = []
        hurt._clear_path = lambda name: returned.append(name)
        with self.assertRaises(SegmentYield):
            hurt._phase_erika()
        self.assertEqual(returned, [])
        short = CeruleanJourney.__new__(CeruleanJourney)
        short.config = {"segment": "brock"}
        short.state = {"zone_id": "pokered:CELADON_GYM"}
        short._ensure_celadon = lambda: None
        short.defeated = lambda trainer: False
        short.prepare_lead = lambda: False
        short._healing = False
        short.party = lambda: [{"pp": {"iceBeam": 7}, "maxPP": {"iceBeam": 10}}]
        healed = []
        short.heal_here = lambda name: healed.append(name)
        short._clear_path = lambda name: returned.append(name)
        short.fight = lambda trainer: (_ for _ in ()).throw(AssertionError("battle started"))
        with self.assertRaises(SegmentYield):
            short._phase_erika()
        self.assertEqual(healed, ["CeladonPokecenter"])
        self.assertEqual(returned, [])

    def test_beaten_anne_rival_leaves_the_captain_door(self):
        import tempfile
        from tools.harness.brock_journey import ProtocolError
        from tools.harness.cerulean_journey import CeruleanJourney
        models, manifest, compact = self._kanto_models()
        deck_id = "pokered:SS_ANNE_2F"
        rival_id = deck_id + ":objects:2"
        deck = models[deck_id]
        door = next(event for event in deck.events["warps"] if event["id"] == deck_id + ":warps:9")
        point = (door["x"], door["y"])
        rival = next(event for event in deck.events["objects"] if event["id"] == rival_id)
        self.assertEqual((rival["x"], rival["y"]), point)

        def driver(beaten):
            journey = CeruleanJourney.for_segment(
                None, tempfile.mkdtemp(), {"name": "brock-continue", "segment": "brock"})
            journey.models = models
            journey.map_manifest = manifest
            journey.doors = compact["door_tiles"]
            journey.source_trainers = {
                rival_id: {
                    "id": rival_id,
                    "map_id": deck_id,
                    "x": rival["x"] - deck.padding,
                    "y": rival["y"],
                },
            }
            journey.state = {
                "zone_id": deck_id,
                "player": {"x": point[0], "y": point[1] + 4, "facing": "up"},
                "npcs": [{"x": 3, "y": 11}],
                "session": {"flags": {"trainers": {rival_id: beaten}, "quest": {}}},
            }
            return journey

        closed = driver(True)
        closed._block_trainers()
        self.assertIn(point, closed._route_blocks[deck_id])
        with self.assertRaisesRegex(ProtocolError, "no bounded staged source route"):
            closed.route_portal("pokered:SS_ANNE_CAPTAINS_ROOM")
        closed._release_captain_door()
        self.assertNotIn(point, closed._route_blocks[deck_id])
        portal = closed.route_portal("pokered:SS_ANNE_CAPTAINS_ROOM")
        self.assertEqual(portal[0], point)
        self.assertEqual(portal[1], "warp")
        self.assertEqual(portal[3][0], "pokered:SS_ANNE_CAPTAINS_ROOM")
        standing = driver(False)
        standing._block_trainers()
        standing._release_captain_door()
        self.assertIn(point, standing._route_blocks[deck_id])

    def test_collected_dome_fossil_opens_the_b2f_exit(self):
        import json
        from pathlib import Path
        from tools.harness.brock_journey import ProtocolError, route_blocks
        from tools.harness.cerulean_journey import CeruleanJourney
        repo = Path(__file__).resolve().parents[2]
        models, manifest, compact = self._kanto_models()
        export = json.loads((repo / "Source/dev/ceruleanJourney.json").read_text())
        b2f = models["pokered:MT_MOON_B2F"]
        dome = "pokered:MT_MOON_B2F:objects:6"
        helix = "pokered:MT_MOON_B2F:objects:7"
        nerd = "pokered:MT_MOON_B2F:objects:1"
        tiles = {event["id"]: (event["x"], event["y"]) for event in b2f.events["objects"]}
        self.assertEqual(tiles[dome], (12, 6))
        self.assertEqual(tiles[helix], (13, 6))
        self.assertEqual(tiles[nerd], (12, 8))
        closed = route_blocks({b2f.name: b2f}, [], set())[b2f.name]
        opened = route_blocks({b2f.name: b2f}, [], set(), {dome})[b2f.name]
        self.assertIn((12, 6), closed)
        self.assertNotIn((12, 6), opened)
        self.assertIn((13, 6), opened)
        # The standing Super Nerd keeps his tile even if that id is listed.
        stood = route_blocks(
            {b2f.name: b2f},
            [row for row in export["trainers"].values() if row.get("id") == nerd],
            {nerd}, {nerd})[b2f.name]
        self.assertIn((12, 8), stood)
        defeated = {trainer_id for trainer_id in export["trainers"]
                    if trainer_id.startswith("pokered:MT_MOON_") or "ROUTE_3" in trainer_id}
        city = "pokered:CERULEAN_CITY"

        def driver(quest):
            journey = CeruleanJourney.for_segment(None, __import__("tempfile").mkdtemp(),
                                                  {"name": "brock-continue", "segment": "brock"})
            journey.models = models
            journey.map_manifest = manifest
            journey.doors = compact["door_tiles"]
            journey.source_trainers = export["trainers"]
            journey.state = {
                "zone_id": "pokered:MT_MOON_B2F",
                "player": {"x": 12, "y": 7, "facing": "up"},
                "npcs": [],
                "session": {"flags": {
                    "trainers": {trainer_id: True for trainer_id in defeated},
                    "quest": quest,
                }},
            }
            return journey

        blocked = driver({})
        with self.assertRaisesRegex(ProtocolError, "no trainer opens a path to the required goal"):
            blocked._required_fights(city)
        walking = driver({
            "EVENT_GOT_DOME_FOSSIL": True,
            "PICKUP:pokered:MT_MOON_1F:objects:9": True,
        })
        plan = walking._required_fights(city)
        self.assertIsInstance(plan, list)
        self.assertFalse(any(trainer_id.startswith("pokered:MT_MOON_") for trainer_id in plan))
        floor = walking._route_blocks["pokered:MT_MOON_B2F"]
        self.assertNotIn((12, 6), floor)
        self.assertIn((13, 6), floor)
        self.assertIn((12, 8), floor)
        stone = next(event for event in models["pokered:MT_MOON_1F"].events["objects"]
                     if event["id"] == "pokered:MT_MOON_1F:objects:9")
        self.assertNotIn((stone["x"], stone["y"]), walking._route_blocks["pokered:MT_MOON_1F"])

    def test_fossil_room_heals_at_cerulean_when_the_nerd_closes_the_cave(self):
        import json
        from pathlib import Path
        from tools.harness.protocol import ProtocolError
        from tools.harness.cerulean_journey import CeruleanJourney
        repo = Path(__file__).resolve().parents[2]
        models, manifest, compact = self._kanto_models()
        export = json.loads((repo / "Source/dev/ceruleanJourney.json").read_text())
        defeated = {trainer_id for trainer_id in export["trainers"]
                    if trainer_id.startswith("pokered:MT_MOON_") or "ROUTE_3" in trainer_id}
        journey = CeruleanJourney.for_segment(None, __import__("tempfile").mkdtemp(),
                                              {"name": "brock-continue", "segment": "brock"})
        journey.models = models
        journey.map_manifest = manifest
        journey.doors = compact["door_tiles"]
        journey.source_trainers = export["trainers"]
        journey.state = {
            "zone_id": "pokered:MT_MOON_B2F",
            "player": {"x": 12, "y": 7, "facing": "up"},
            "npcs": [{"x": 13, "y": 7, "source_event_id": "pokered:MT_MOON_B2F:objects:1"}],
            "session": {"flags": {
                "trainers": {trainer_id: True for trainer_id in defeated},
                "quest": {
                    "EVENT_GOT_DOME_FOSSIL": True,
                    "PICKUP:pokered:MT_MOON_1F:objects:9": True,
                },
            }},
        }
        journey._block_trainers()
        with self.assertRaisesRegex(ProtocolError, "no bounded staged source route"):
            journey.route_portal(journey.zone("MtMoonPokecenter"))
        self.assertIsNotNone(journey.route_portal(journey.zone("CeruleanPokecenter")))
        self.assertEqual(journey._reachable_center_name(), "CeruleanPokecenter")
        journey.party = lambda: [{"hp": 44, "maxHP": 64, "species": "wartortle"}]
        journey.quantity = lambda item: 0
        healed = []
        journey.heal_here = lambda name: healed.append(name)
        self.assertTrue(journey.prepare_lead())
        self.assertEqual(healed, ["CeruleanPokecenter"])
        self.assertFalse(journey._healing)
        # The south stairwell and the west 1F still use the Mt. Moon Center.
        journey.state["player"] = {"x": 15, "y": 26, "facing": "up"}
        self.assertEqual(journey._reachable_center_name(), "MtMoonPokecenter")
        journey.state["zone_id"] = "pokered:MT_MOON_1F"
        journey.state["player"] = {"x": 7, "y": 24, "facing": "left"}
        journey.state["npcs"] = []
        self.assertEqual(journey._reachable_center_name(), "MtMoonPokecenter")

    def test_cross_map_plan_keeps_only_the_route_maps(self):
        from tools.harness.cerulean_journey import route_sight_trainers
        moon = {
            "pokered:MT_MOON_1F", "pokered:MT_MOON_B1F", "pokered:MT_MOON_B2F",
        }
        trainers = [
            {"id": "pokered:MT_MOON_B2F:objects:2", "map_id": "pokered:MT_MOON_B2F"},
            {"id": "pokered:ROUTE_24:objects:3", "map_id": "pokered:ROUTE_24"},
            {"id": "pokered:CERULEAN_GYM:objects:2", "map_id": "pokered:CERULEAN_GYM"},
        ]
        chosen = route_sight_trainers(trainers, moon)
        self.assertEqual([row["id"] for row in chosen], ["pokered:MT_MOON_B2F:objects:2"])

    def test_route_blocks_skip_rival_rows_without_a_tile(self):
        from tools.harness.brock_journey import route_blocks
        repo = Path(__file__).resolve().parents[2]
        export = json.loads((repo / 'Source/dev/ceruleanJourney.json').read_text())
        model = self._source_model('CeruleanCity')
        rival = export['rivals']['pokered:CERULEAN_CITY:objects:1']['squirtle']
        self.assertNotIn('x', rival)
        self.assertEqual(rival.get('map_id'), model.name)
        trainers = [row for row in export['trainers'].values() if row.get('map_id') == model.name]
        trainers.append(rival)
        blocked = route_blocks({model.name: model}, trainers, set())[model.name]
        objects = {(event['x'], event['y']) for event in model.events['objects']}
        self.assertTrue(objects <= blocked)
        placed = next(row for row in trainers if type(row.get('x')) is int)
        self.assertIn((placed['x'] + model.padding, placed['y']), blocked)

    def test_gym_plans_the_jr_trainer_before_misty(self):
        from tools.harness.brock_journey import plan_required_fights, route_blocks
        repo = Path(__file__).resolve().parents[2]
        export = json.loads((repo / 'Source/dev/ceruleanJourney.json').read_text())
        model = self._source_model('CeruleanGym')
        trainers = [row for row in export['trainers'].values() if row.get('map_id') == model.name]
        misty = next(event for event in model.events['objects'] if event['id'].endswith(':objects:1'))
        approaches = set(model.approaches((misty['x'], misty['y'])))
        junior = 'pokered:CERULEAN_GYM:objects:2'
        for origin in ((5, 13), (6, 13)):
            plan = plan_required_fights(model, origin, approaches, trainers)
            self.assertEqual(plan, [junior])
            blocked = route_blocks({model.name: model}, trainers, set(plan))[model.name]
            model.path(origin, approaches, blocked)
            self.assertEqual(plan_required_fights(model, origin, approaches, trainers, {junior}), [])

    def test_misty_approaches_are_inside_the_other_gym_trainer_sight(self):
        from tools.harness.brock_journey import route_blocks
        repo = Path(__file__).resolve().parents[2]
        export = json.loads((repo / 'Source/dev/ceruleanJourney.json').read_text())
        model = self._source_model('CeruleanGym')
        trainers = [row for row in export['trainers'].values() if row.get('map_id') == model.name]
        blocked = route_blocks({model.name: model}, trainers, set())[model.name]
        misty = next(event for event in model.events['objects'] if event['id'].endswith(':objects:1'))
        approaches = set(model.approaches((misty['x'], misty['y'])))
        self.assertTrue(approaches)
        for origin in ((5, 13), (6, 13)):
            with self.assertRaisesRegex(ProtocolError, 'no source-valid Brock path'):
                model.path(origin, approaches, blocked)

    def test_rate_drops_a_collapsed_teardown_sample_and_never_publishes_zero(self):
        from tools.harness.restarting import bytes_per_minute
        grown = [
            {'t': 0, 'simulator_bytes': 1000000},
            {'t': 60, 'simulator_bytes': 1000000 + 60 * 1000000},
            {'t': 61, 'simulator_bytes': 12000},
        ]
        original = [dict(row) for row in grown]
        self.assertEqual(bytes_per_minute(grown), 60 * 1000000)
        self.assertEqual(grown, original)
        steady = [
            {'t': 0, 'simulator_bytes': 1000000},
            {'t': 60, 'simulator_bytes': 1000000 + 30 * 1000000},
        ]
        self.assertEqual(bytes_per_minute(steady), 30 * 1000000)
        flat = [
            {'t': 0, 'simulator_bytes': 5000000},
            {'t': 45, 'simulator_bytes': 5000000},
        ]
        self.assertIsNone(bytes_per_minute(flat))
        declined = [
            {'t': 0, 'simulator_bytes': 9000000},
            {'t': 40, 'simulator_bytes': 8000000},
            {'t': 41, 'simulator_bytes': 100},
        ]
        self.assertIsNone(bytes_per_minute(declined))
        short_tail = [
            {'t': 0, 'simulator_bytes': 1000},
            {'t': 10, 'simulator_bytes': 50000},
            {'t': 11, 'simulator_bytes': 1},
        ]
        self.assertIsNone(bytes_per_minute(short_tail))

    def test_text_confirmed_fight_backs_out_before_a_low_hp_ball(self):
        # Route 24 left the command menu closed behind "SP. ATK rose!".
        # The A that cleared it also confirmed FIGHT, and Bubble KO'd the
        # Bellsprout from 12/38 and from 4/38. Back out, then throw.
        from tools.harness.brock_journey import BrockJourney
        from tools.tests import _env as host_env
        journey = BrockJourney(None, str(host_env.scratch_dir('brock')), {})
        journey.training_mode = 'capture'
        journey.capture_pending = True
        members = [{'species': 'wartortle', 'hp': 28, 'maxHP': 74}]
        stock = {'money': 6596, 'quantities': {'pokeBall': 15}, 'slots': [{'id': 'pokeBall', 'quantity': 15}]}
        move = {
            'key': 'bubble', 'index': 1, 'pp': 30, 'power': 20, 'accuracy': 100,
            'effective_accuracy': 100, 'category': 'special', 'effectiveness': 0.5,
            'stab': 1.5, 'attack': 40, 'defense': 17,
        }
        battle = {
            'trainerName': None, 'phase': 'command', 'inMoveSelect': False,
            'message': "BELLSPROUT's SP. ATK rose!", 'outcome': 'ongoing', 'introPhase': 'ready',
            'menu': {'active': False, 'selected': 1, 'options': ['FIGHT', 'BAG', 'POKEMON', 'RUN'], 'columns': 2},
            'moveMenu': {'active': False, 'selected': 1, 'columns': 1},
            'player': {'level': 26, 'hp': 28, 'maxHP': 74, 'species': 'wartortle', 'stat_stages': {'acc': 0}},
            'enemy': {'species': 'bellsprout', 'level': 13, 'hp': 12, 'maxHP': 38},
            'legal_moves': [move],
        }
        journey.state = {'root': 'battle', 'battle': battle, 'session': {'party': {'active': 1}}}
        journey.party = lambda: members
        journey.inventory = lambda: stock
        journey.quantity = lambda item: stock['quantities'].get(item, 0)
        journey.checkpoint = lambda label: None
        journey.select = lambda *args: None
        commands = []

        def send(*cmds, **kwargs):
            commands.extend(cmds)
            text = [cmd for cmd in cmds if isinstance(cmd, str)]
            if 'press b' in text and battle.get('inMoveSelect'):
                battle['inMoveSelect'] = False
                battle['menu']['active'] = True
                return journey.state
            if any(cmd == 'press a' for cmd in text) and not battle['menu']['active'] and not battle.get('inMoveSelect'):
                battle['inMoveSelect'] = True
                battle['menu']['active'] = True
                battle['moveMenu']['active'] = True
                return journey.state
            if (any(cmd == 'press a' for cmd in text) and battle['menu']['active']
                    and not battle.get('inMoveSelect') and journey.state['root'] == 'battle'
                    and 'capture_result' not in battle):
                journey.state['root'] = 'bag'
                return journey.state
            if any(cmd == 'press a' for cmd in text) and journey.state['root'] == 'bag':
                stock['quantities']['pokeBall'] -= 1
                battle['capture_result'] = {'caught': True, 'checks': 3}
                members.append({'species': 'bellsprout', 'hp': 12, 'maxHP': 38})
                journey.state['root'] = 'battle'
                battle['phase'] = 'ended'
                battle['outcome'] = 'caught'
                journey.state['last_battle_outcome'] = {
                    'kind': 'caught', 'won': True, 'blackout': False, 'player_hp': 28, 'enemy_hp': 12,
                }
                return journey.state
            if battle.get('phase') == 'ended' and any(cmd == 'press a' for cmd in text):
                journey.state['root'] = 'overworld'
            return journey.state

        journey.send = send
        won, fainted = journey.battle('preparation-1')
        self.assertTrue(won)
        self.assertFalse(fainted)
        self.assertFalse(journey.capture_pending)
        self.assertEqual(stock['quantities']['pokeBall'], 14)
        backed_out = commands.index('press b')
        self.assertIn('press a', commands[:backed_out])
        self.assertIn('press a', commands[backed_out + 1:])
        healthy = dict(battle, phase='command', inMoveSelect=True, outcome='ongoing')
        healthy['enemy'] = {'species': 'bellsprout', 'level': 13, 'hp': 38, 'maxHP': 38}
        healthy['menu'] = {'active': True, 'selected': 1, 'options': ['FIGHT', 'BAG', 'POKEMON', 'RUN'], 'columns': 2}
        journey.capture_pending = True
        journey.state['root'] = 'battle'
        self.assertFalse(journey._capture_back_to_menu(healthy))


if __name__ == "__main__":
    unittest.main()
