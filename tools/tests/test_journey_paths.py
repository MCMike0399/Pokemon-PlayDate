import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.harness.journey_client import JourneyClient
from tools.harness.journeys import DIRECTIONS, Journey, lookup
from tools.harness.parcel_journey import LAB_DOORS, LAB_ENTRY, PALLET_LAB_DOOR, PALLET_OUTSIDE_LAB
from tools.harness.protocol import ProtocolError


class JourneySnapshotPaths(unittest.TestCase):
    def test_one_based_moves_match_runtime_paths(self):
        state = {"pokemon": {"moves": ["scratch", "growl", "ember"]}}
        self.assertEqual(lookup(state, "pokemon.moves.1"), "scratch")
        self.assertEqual(lookup(state, "pokemon.moves.3"), "ember")
        self.assertIsNone(lookup(state, "pokemon.moves.0"))
        self.assertIsNone(lookup(state, "pokemon.moves.4"))

    def test_nested_records_and_false_values_are_retained(self):
        state = {"party": [{"hp": 0, "alive": False}]}
        self.assertEqual(lookup(state, "party.1.hp"), 0)
        self.assertIs(lookup(state, "party.1.alive"), False)
        self.assertIsNone(lookup(state, "party.2.hp"))
        self.assertIsNone(lookup(state, "missing.path"))

    def test_journey_commands_pass_through_the_client_adapter(self):
        class FakeClient:
            def __init__(self):
                self.calls = []

            def ready(self, timeout=15):
                self.calls.append(("ready", timeout))
                return {"status": "ready"}

            def send(self, commands, timeout=60, max_frames=1800):
                self.calls.append(("send", list(commands), timeout, max_frames))
                return {"snapshot": {"commands": list(commands)}}

            def recover(self, timeout=5):
                self.calls.append(("recover", timeout))
                return {"snapshot": {"recovered": timeout}}

            def quiesce(self):
                self.calls.append(("quiesce",))
                return {"quiescent": True}

            def close(self):
                self.calls.append(("close",))
                return "closed"

        client = FakeClient()
        adapter = JourneyClient(client)
        self.assertEqual(adapter.ready(4)["status"], "ready")
        self.assertEqual(adapter.send(["press a"], 7, 11)["snapshot"]["commands"], ["press a"])
        self.assertEqual(adapter.recover(2)["snapshot"]["recovered"], 2)
        self.assertTrue(adapter.quiesce()["quiescent"])
        self.assertEqual(adapter.close(), "closed")
        self.assertEqual(client.calls, [
            ("ready", 4),
            ("send", ["press a"], 7, 11),
            ("recover", 2),
            ("quiesce",),
            ("close",),
        ])
        forwarded = []

        class RecordingClient(JourneyClient):
            def send(self, commands, timeout=60, max_frames=1800):
                forwarded.append((list(commands), timeout, max_frames))
                return super().send(commands, timeout, max_frames)

        client.calls.clear()
        with tempfile.TemporaryDirectory() as directory, patch("tools.harness.journeys.JourneyClient", RecordingClient):
            journey = Journey(client, Path(directory), {"name": "adapter"})
            state = journey.send("hold b")
        self.assertEqual(state["commands"], ["hold b"])
        self.assertEqual(forwarded, [(["hold b"], 60, 1800)])
        self.assertEqual(client.calls, [("send", ["hold b"], 60, 1800)])

    def test_checked_read_delegates_to_client_read(self):
        seen = {}

        class FakeClient:
            def read(self, filename):
                seen["filename"] = filename
                return {"status": "ok", "id": 4}

        adapter = JourneyClient(FakeClient())
        self.assertEqual(adapter.read("result.json"), {"status": "ok", "id": 4})
        self.assertEqual(seen["filename"], "result.json")

    def test_checked_read_rejects_a_missing_or_non_object_reply(self):
        class FakeClient:
            def __init__(self, value):
                self.value = value

            def read(self, filename):
                if isinstance(self.value, Exception):
                    raise self.value
                return self.value

        with self.assertRaises(ProtocolError):
            JourneyClient(FakeClient(None)).read("result.json")
        with self.assertRaises(ProtocolError):
            JourneyClient(FakeClient(["ok"])).read("result.json")
        with self.assertRaises(ProtocolError):
            JourneyClient(FakeClient(ProtocolError("wrong session_id"))).read("result.json")

    def test_interior_roundtrip_uses_imported_lab_landmarks(self):
        # pret/pokered af519899, padded the same way Source/data/maps.lua registers them.
        self.assertEqual((PALLET_LAB_DOOR["x"], PALLET_LAB_DOOR["y"]), (12, 11))
        self.assertEqual(PALLET_LAB_DOOR["toX"], 6)
        self.assertEqual(PALLET_LAB_DOOR["toY"], 10)
        self.assertEqual(LAB_ENTRY, (6, 10))
        self.assertEqual(PALLET_OUTSIDE_LAB, (12, 12))
        self.assertEqual(sorted((door["x"], door["y"]) for door in LAB_DOORS), [(5, 11), (6, 11)])
        recorded = []

        class Recording(Journey):
            def reset(self, **kwargs):
                recorded.append(("reset", kwargs))

            def walk(self, direction, count=1, record=None, arrival=None, root="overworld"):
                recorded.append(("walk", direction, count, record, arrival))

            def require(self, **values):
                recorded.append(("require", values))

            def checkpoint(self, name):
                recorded.append(("checkpoint", name))

        Recording(object(), Path("."), {"name": "interiors"}).interiors()
        walks = [item for item in recorded if item[0] == "walk"]
        by_record = {item[3]: item for item in walks if item[3]}
        self.assertEqual(by_record["red-house-enter"][4], ("reds_house", 3, 7))
        self.assertEqual(by_record["stairs-up"][4], ("reds_house_2f", 9, 2))
        self.assertEqual(by_record["stairs-return"][4], ("reds_house", 9, 2))
        self.assertEqual(by_record["red-house-exit"][4], ("pallet_town", 5, 5))
        self.assertEqual(by_record["blue-house-enter"][4], ("blues_house", 3, 7))
        self.assertEqual(by_record["blue-house-exit"][4], ("pallet_town", 13, 5))
        self.assertEqual(by_record["lab-enter"][4], ("oaks_lab", 6, 10))
        self.assertEqual(by_record["lab-exit"][4], ("pallet_town", 12, 12))
        self.assertIn(("checkpoint", "interior-roundtrips-complete"), recorded)

        x, y = 13, 5
        passed_blue = False
        approach = []
        for _, direction, count, record, _arrival in walks:
            if record == "blue-house-exit":
                passed_blue = True
                continue
            if not passed_blue:
                continue
            if record == "lab-enter":
                self.assertEqual((direction, count, x, y), ("up", 1, 12, 12))
                break
            dx, dy = DIRECTIONS[direction]
            for _ in range(count):
                x += dx
                y += dy
                approach.append((x, y))
        else:
            self.fail("lab enter missing after the blue house leg")

        x, y = 6, 10
        entered = False
        interior = []
        for _, direction, count, record, _arrival in walks:
            if record == "lab-enter":
                entered = True
                continue
            if not entered:
                continue
            if record == "lab-exit":
                self.assertEqual((direction, count), ("down", 1))
                self.assertIn((x, y), {(5, 11), (6, 11)})
                break
            dx, dy = DIRECTIONS[direction]
            for _ in range(count):
                x += dx
                y += dy
                interior.append((x, y))
        else:
            self.fail("lab exit missing")

        root = Path(__file__).resolve().parents[2] / "Source/data/zRemainder"

        def open_cells(filename, pad, width):
            rows = json.loads((root / filename).read_text())["collision"]
            raw = len(rows[0])
            cells = set()
            for gy, row in enumerate(rows):
                for gx, blocked in enumerate(row):
                    if blocked == 0:
                        cells.add((gx + pad, gy))
            self.assertEqual(width - raw - pad >= 0, True)
            return cells

        pallet = open_cells("PalletTown.json", 0, 20)
        lab = open_cells("OaksLab.json", 1, 13)
        self.assertEqual((12, 11) in pallet, True)
        self.assertTrue(set(approach) <= pallet)
        self.assertTrue(set(interior) <= lab)
        self.assertIn((6, 11), lab)

    def test_midgame_pause_checks_use_the_checked_read(self):
        from tools.harness import cerulean_journey as cj
        from tools.harness import midgame_journey as mj

        class NoRuntime:
            def send(self, *args, **kwargs):
                raise AssertionError("host boundary test attempted runtime input")

        result = {
            "id": 7, "tick": 11, "status": "ok", "history_paused": True,
            "snapshot": {
                "root": "overworld", "overworld": "explore",
                "player": {"settled": True, "moving": False, "isJumping": False, "pendingEdgeDoor": False},
            },
        }
        reads = []

        class Client:
            def __init__(self):
                self.history = self.History()

            class History:
                pause = {"id": 7, "tick": 11}

                def clear(self, deadline):
                    self.deadline = deadline

            def read(self, filename):
                reads.append(("client", filename))
                return dict(result)

        driver = mj.MidgameJourney(NoRuntime(), "/unused", dict(
            name="midgame-natural", starter="squirtle", packet="5.5c", content_scope="critical"))
        driver.client = Client()
        original = JourneyClient.read

        def wrapped(adapter, filename):
            reads.append(("adapter", filename))
            return original(adapter, filename)

        class Stopped(Exception):
            pass

        with patch.object(JourneyClient, "read", wrapped), \
                patch.object(driver, "zone", side_effect=lambda name: name), \
                patch.object(driver, "travel"), patch.object(driver, "send"), \
                patch.object(cj.CeruleanJourney, "heal_here", return_value="healed"):
            self.assertEqual(driver.heal_here("LavenderPokecenter"), "healed")
        with patch.object(JourneyClient, "read", wrapped), \
                patch.object(driver, "send"), \
                patch.object(cj.CeruleanJourney, "save", side_effect=Stopped):
            with self.assertRaises(Stopped):
                driver.save()
        self.assertEqual(reads, [
            ("adapter", "result.json"), ("client", "result.json"),
            ("adapter", "result.json"), ("client", "result.json"),
        ])
