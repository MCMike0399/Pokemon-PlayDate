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
        self.assertEqual(by_record["red-house-enter"][4], ("reds_house", 5, 6))
        self.assertEqual(by_record["stairs-up"][4], ("reds_house_2f", 9, 1))
        self.assertEqual(by_record["stairs-return"][4], ("reds_house", 9, 1))
        self.assertEqual(by_record["red-house-exit"][4], ("pallet_town", 5, 6))
        self.assertEqual(by_record["blue-house-enter"][4], ("blues_house", 5, 6))
        self.assertEqual(by_record["blue-house-exit"][4], ("pallet_town", 13, 6))
        self.assertEqual(by_record["lab-enter"][4], ("oaks_lab", 6, 10))
        self.assertEqual(by_record["lab-exit"][4], ("pallet_town", 12, 12))
        self.assertIn(("checkpoint", "interior-roundtrips-complete"), recorded)

        x, y = 13, 6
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

    def _drive_intro(self, won, lost, payout, delta, money, before=3000):
        recorded = []

        class Recording(Journey):
            def reset(self, **kwargs):
                recorded.append(("reset", kwargs))

            def walk(self, direction, count=1, record=None, arrival=None, root="overworld"):
                recorded.append(("walk", direction, count, record, arrival, root))

            def face(self, direction):
                recorded.append(("face", direction))

            def require(self, **values):
                recorded.append(("require", values))

            def checkpoint(self, name):
                recorded.append(("checkpoint", name))

            def dialog(self):
                recorded.append(("dialog",))

            def await_value(self, path, value, frames=180):
                recorded.append(("await", path, value))

            def send(self, *commands):
                recorded.append(("send", commands))

            def battle(self, name, strategy="attack", expected=None):
                self.state["session"]["inventory"]["money"] = money
                self.state["last_battle_outcome"] = {
                    "won": won, "payout": payout, "money_delta": delta,
                }
                if lost:
                    # natural_intro reads the healed HP only after a loss.
                    self.state["pokemon"] = {"hp": 22, "maxHP": 22}
                return won, lost

        driver = Recording(object(), Path("."), {"name": "intro", "starter": "squirtle"})
        driver.state = {"session": {"inventory": {"money": before}}}
        driver.natural_intro()
        return recorded

    def test_intro_uses_padded_house_and_imported_lab(self):
        recorded = self._drive_intro(True, False, 175, 175, 3175)
        walks = [item for item in recorded if item[0] == "walk"]
        by_record = {item[3]: item for item in walks if item[3]}
        self.assertEqual(by_record["stairs-down"][4], ("reds_house", 9, 1))
        self.assertEqual(by_record["door-exterior"][4], ("pallet_town", 5, 6))
        self.assertEqual(by_record["grass-oak-stop"][5], "dialog")
        self.assertIn(("await", "zone", "kanto_oaks_lab"), recorded)
        self.assertEqual(
            [item for item in recorded if item[0] == "await" and item[1] == "root"],
            [("await", "root", "dialog"), ("await", "root", "dialog")],
        )
        self.assertIn(("face", "up"), recorded)

        root = Path(__file__).resolve().parents[2] / "Source/data/zRemainder"

        def grid(filename, pad, width, opens=()):
            rows = json.loads((root / filename).read_text(encoding="utf-8"))["collision"]
            right = width - len(rows[0]) - pad
            cells = [[1] * pad + list(row) + [1] * right for row in rows]
            for x, y in opens:
                cells[y][x] = 0
            return cells

        bedroom = grid("RedsHouse2F.json", 2, 13)
        house = grid("RedsHouse1F.json", 2, 13, opens=((5, 5),))
        pallet = grid("PalletTown.json", 0, 20, opens=((9, 0),))
        lab = grid("OaksLab.json", 1, 13)

        def step_on(cells, x, y, label):
            self.assertEqual(cells[y][x], 0, f"{label} {(x, y)} is solid")
            return x, y

        x, y = 5, 3
        self.assertEqual(bedroom[y - 2][x], 0)
        self.assertEqual(bedroom[0][x], 1)
        phase = "bedroom"
        for _, direction, count, record, arrival, _root in walks:
            dx, dy = DIRECTIONS[direction]
            for step in range(count):
                x, y = x + dx, y + dy
                last = step == count - 1
                if phase == "bedroom" and record == "stairs-down" and last:
                    self.assertEqual((x, y), (9, 1))
                    step_on(bedroom, x, y, "stairs")
                    x, y = arrival[1], arrival[2]
                    phase = "house"
                    continue
                if phase == "house" and record == "door-exterior" and last:
                    # The mat is the cell the step leaves. Walking down off it warps.
                    self.assertEqual((x - dx, y - dy), (5, 7))
                    step_on(house, x - dx, y - dy, "exit mat")
                    x, y = arrival[1], arrival[2]
                    phase = "pallet"
                    continue
                if phase == "pallet" and record == "grass-oak-stop" and last:
                    self.assertEqual((x, y), (8, 2))
                    step_on(pallet, x, y, "oak stop")
                    phase = "lab"
                    break
            if phase == "lab":
                break
                if phase == "bedroom":
                    step_on(bedroom, x, y, "bedroom")
                elif phase == "house":
                    step_on(house, x, y, "house")
                elif phase == "pallet":
                    self.assertGreater(y, 2, f"oak trigger early at {(x, y)}")
                    self.assertNotIn((x, y), {(5, 5), (13, 5), (12, 11)})
                    step_on(pallet, x, y, "pallet")
        self.assertEqual(phase, "lab")
        self.assertEqual((x, y), (8, 2))
        # Imported lab: land (6, 4), squirtle ball (8, 3), rival aisle x=6 down to y=8.
        x, y = step_on(lab, 6, 4, "lab landing")
        x, y = step_on(lab, 8, 4, "south of squirtle")
        self.assertEqual(lab[3][8], 1)
        for yy in range(5, 9):
            step_on(lab, 6, yy, "rival aisle")

    def _command_battle(self, mode):
        """One command turn, then a scripted win. `mode` decides when FIGHT opens."""
        driver = object.__new__(Journey)
        hold = tempfile.TemporaryDirectory(dir="/var/tmp")
        self.addCleanup(hold.cleanup)
        driver.evidence = Path(hold.name)
        driver.checkpoints = []
        driver.summary = {"checkpoints": driver.checkpoints}
        driver.calls = []
        battle = {
            "phase": "command",
            "introPhase": "ready",
            "inMoveSelect": False,
            "waiting": False,
            "moveMenu": {"active": False, "selected": 1},
            "player": {"hp": 20},
            "enemy": {"hp": 12},
        }
        if mode in {"end-retry", "end-stuck"}:
            battle["phase"] = "ended"
            battle["player"]["hp"] = 14
            battle["enemy"]["hp"] = 0
        if mode == "long-bar":
            battle["frames"] = 500
        driver.state = {"root": "battle", "battle": battle}
        closed_presses = {"n": 0}

        def send(*commands):
            driver.calls.append(commands)
            if commands == ("press a",):
                if battle["phase"] == "ended":
                    if mode == "end-stuck":
                        return driver.state
                    if mode == "end-retry":
                        closed_presses["end"] = closed_presses.get("end", 0) + 1
                        if closed_presses["end"] < 2:
                            return driver.state
                    driver.state = {"root": "overworld", "battle": battle}
                    return driver.state
                if battle.get("inMoveSelect"):
                    battle["phase"] = "script"
                    battle["inMoveSelect"] = False
                    battle["waiting"] = False
                    battle["moveMenu"] = {"active": False, "selected": 1}
                    return driver.state
                closed_presses["n"] += 1
                if mode in {"first", "long-bar", "stuck-bar"} or (mode == "retry" and closed_presses["n"] >= 2):
                    battle["inMoveSelect"] = True
                    battle["moveMenu"] = {"active": True, "selected": 1}
                return driver.state
            if commands == ("wait 8",) and mode == "wait" and closed_presses["n"] >= 1:
                battle["inMoveSelect"] = True
                battle["moveMenu"] = {"active": True, "selected": 1}
                return driver.state
            if (
                len(commands) == 1
                and isinstance(commands[0], str)
                and commands[0].startswith("wait ")
                and battle["phase"] == "script"
                and not battle.get("waiting")
            ):
                if mode == "stuck-bar":
                    return driver.state
                if mode == "long-bar":
                    battle["frames"] -= int(commands[0].split()[1])
                    if battle["frames"] <= 0:
                        battle["waiting"] = True
                    return driver.state
                battle["waiting"] = True
                return driver.state
            if commands and isinstance(commands[0], str) and commands[0].startswith("record "):
                battle["phase"] = "ended"
                battle["enemy"]["hp"] = 0
                battle["player"]["hp"] = 20
                return driver.state
            return driver.state

        driver.send = send
        return driver

    def _until_move_checkpoint(self, driver):
        prefix = []
        for call in driver.calls:
            prefix.append(call)
            if call == ("shot rival-moves-00",):
                return prefix
        self.fail("move checkpoint was not recorded")

    def test_won_lab_fight_requires_the_pinned_payout(self):
        # The pinned lab prize is 175. A win that pays nothing, or whose wallet
        # does not gain that prize, stops the journey. A loss does not.
        with self.assertRaisesRegex(ProtocolError, "lab rival payout"):
            self._drive_intro(True, False, 0, 0, 3000)
        with self.assertRaisesRegex(ProtocolError, "lab rival payout"):
            self._drive_intro(True, False, 175, 0, 3175)
        with self.assertRaisesRegex(ProtocolError, "lab rival payout"):
            self._drive_intro(True, False, 175, 175, 3000)
        self._drive_intro(True, False, 175, 175, 3175)
        self._drive_intro(False, True, 0, 0, 3000)

    def test_command_retries_a_until_move_select_opens(self):
        # A during the HP bar does not open FIGHT. The next A, after a short wait, does.
        retry = self._command_battle("retry")
        won, lost = retry.battle("rival")
        self.assertEqual((won, lost), (True, False))
        prefix = self._until_move_checkpoint(retry)
        self.assertEqual(prefix[-4:], [("press a",), ("wait 8",), ("press a",), ("shot rival-moves-00",)])
        self.assertEqual(retry.calls[len(prefix)], ("press a",))

        # The same A opens FIGHT when the bar is already idle, with no extra wait.
        first = self._command_battle("first")
        self.assertEqual(first.battle("rival"), (True, False))
        opened = self._until_move_checkpoint(first)
        self.assertEqual(opened[-2:], [("press a",), ("shot rival-moves-00",)])
        self.assertNotIn(("wait 8",), opened)

        # A wait that opens the menu must not be followed by another A before the checkpoint.
        waited = self._command_battle("wait")
        self.assertEqual(waited.battle("rival"), (True, False))
        opened = self._until_move_checkpoint(waited)
        self.assertEqual(opened[-3:], [("press a",), ("wait 8",), ("shot rival-moves-00",)])

    def test_catch_pages_stay_inside_the_battle_until_the_outcome_is_published(self):
        # The dex dialog, source page, and nickname question cover the ended
        # catch before last_battle_outcome is written. Those pages stay in the
        # battle loop. Once the outcome is caught, the loop may leave.
        from tools.harness.brock_journey import BrockJourney
        journey = object.__new__(BrockJourney)
        journey.state = {
            "root": "dialog",
            "battle": {"phase": "ended", "outcome": "caught"},
            "last_battle_outcome": {"kind": "run"},
        }
        seen = []
        journey.dialog = lambda: seen.append("dialog")
        journey.dismiss_nickname = lambda: seen.append("naming")
        journey.send = lambda *commands: seen.append(commands)
        self.assertTrue(journey.finish_catch_pages())
        self.assertEqual(seen, ["dialog"])
        journey.state["root"] = "pokedex"
        self.assertTrue(journey.finish_catch_pages())
        self.assertEqual(seen[-1], ("press a",))
        journey.state["root"] = "naming"
        self.assertTrue(journey.finish_catch_pages())
        self.assertEqual(seen[-1], "naming")
        # The stub above leaves the nickname screen up, so the gift helper runs.
        # A catch decline returns to the ended battle and must not wait for a dialog.
        caught = object.__new__(BrockJourney)
        caught.state = {
            "root": "naming",
            "battle": {"phase": "ended", "outcome": "caught"},
            "last_battle_outcome": {"kind": "run"},
        }
        caught_seen = []

        def decline(*commands):
            caught_seen.append(commands)
            caught.state = {**caught.state, "root": "battle"}

        caught.send = decline
        caught.dialog = lambda: caught_seen.append("dialog")
        caught.dismiss_nickname = lambda: caught_seen.append("naming")
        self.assertTrue(caught.finish_catch_pages())
        self.assertEqual(caught_seen, [("press b",)])
        journey.state["last_battle_outcome"] = {"kind": "caught"}
        self.assertFalse(journey.finish_catch_pages())
        journey.state["root"] = "overworld"
        journey.state["last_battle_outcome"] = {"kind": "run"}
        self.assertFalse(journey.finish_catch_pages())

    def test_command_stops_when_move_select_never_opens(self):
        driver = self._command_battle("never")
        with self.assertRaisesRegex(ProtocolError, "move select did not open"):
            driver.battle("rival")
        self.assertEqual(driver.calls.count(("press a",)), 6)
        self.assertEqual(driver.calls.count(("wait 8",)), 6)
        self.assertNotIn(("shot rival-moves-00",), driver.calls)

    def test_ended_battle_retries_a_until_the_root_leaves(self):
        retry = self._command_battle("end-retry")
        self.assertEqual(retry.battle("rival"), (True, False))
        ended = retry.calls.index(("shot rival-ended",))
        self.assertEqual(retry.calls[ended + 1:ended + 4], [("press a",), ("wait 8",), ("press a",)])
        self.assertEqual(retry.state["root"], "overworld")

        stuck = self._command_battle("end-stuck")
        with self.assertRaisesRegex(ProtocolError, "battle end was not acknowledged"):
            stuck.battle("rival")
        self.assertEqual(stuck.calls.count(("press a",)), 8)
        self.assertEqual(stuck.calls.count(("wait 8",)), 8)
        self.assertEqual(stuck.state["root"], "battle")

    def test_long_script_bar_reaches_the_win_before_the_action_cap(self):
        # An EXP bar leaves waiting false for hundreds of frames. Sampling
        # every 2 frames spends the 240-action budget; a 12-frame sample of a
        # 500-frame bar still reaches the win. A bar that never becomes ready
        # still stops.
        long_bar = self._command_battle("long-bar")
        self.assertEqual(long_bar.battle("rival"), (True, False))
        polls = [
            call for call in long_bar.calls
            if len(call) == 1 and isinstance(call[0], str) and call[0].startswith("wait ") and call[0] != "wait 8"
        ]
        self.assertEqual(polls, [("wait 12",)] * 42)

        stuck = self._command_battle("stuck-bar")
        with self.assertRaisesRegex(ProtocolError, "battle exceeded 240 semantic actions"):
            stuck.battle("rival")
        self.assertEqual(stuck.state["root"], "battle")
        self.assertFalse(stuck.state["battle"].get("waiting"))
        self.assertEqual(stuck.state["battle"]["phase"], "script")
