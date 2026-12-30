import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.harness.journey_client import JourneyClient
from tools.harness.journeys import Journey, lookup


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
