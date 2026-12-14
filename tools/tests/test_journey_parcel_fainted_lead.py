import shutil
import unittest

from tools.harness.parcel_journey import ParcelJourney
from tools.tests import _env as host_env


PARTY = "POKéMON"


class FaintedLeadParcelTests(unittest.TestCase):
    def test_fainted_lead_presses_the_party_slot_before_run(self):
        directory = host_env.scratch_dir("parcel-fainted-lead")
        try:
            class Battle:
                def __init__(self):
                    self.commands = []
                    self.confirmed = []
                    self.state = {
                        "root": "battle",
                        "battle": {
                            "introPhase": "ready",
                            "phase": "command",
                            "trainerName": None,
                            "player": {"hp": 0},
                            "menu": {
                                "active": True,
                                "selected": 1,
                                "columns": 2,
                                "options": ["FIGHT", "ITEM", PARTY, "RUN"],
                            },
                        },
                    }

                def send(self, commands, **kwargs):
                    battle = self.state.get("battle") or {}
                    menu = battle.get("menu") or {}
                    for command in commands:
                        self.commands.append(command)
                        if command == "press down":
                            menu["selected"] = {1: 3, 2: 4}.get(menu["selected"], menu["selected"])
                        elif command == "press right":
                            menu["selected"] = {1: 2, 3: 4}.get(menu["selected"], menu["selected"])
                        elif command == "press a":
                            label = menu["options"][menu["selected"] - 1]
                            hp = battle["player"]["hp"]
                            self.confirmed.append((hp, label))
                            if hp <= 0 and label == PARTY:
                                battle["player"]["hp"] = 20
                                menu["selected"] = 1
                            elif hp > 0 and label == "RUN":
                                self.state = {
                                    "root": "overworld",
                                    "last_battle_outcome": {"kind": "run", "blackout": False},
                                }
                            else:
                                raise AssertionError(f"A on {label} at hp {hp}")
                    return {"snapshot": self.state}

            client = Battle()
            journey = ParcelJourney(client, directory, {"name": "parcel-natural"})
            journey.state = client.state
            journey.flee()
            presses = [command for command in client.commands if isinstance(command, str) and command.startswith("press")]
            self.assertEqual(presses, ["press down", "press a", "press right", "press down", "press a"])
            self.assertEqual(client.confirmed, [(0, PARTY), (20, "RUN")])
            self.assertEqual(journey.summary["wild_encounters"][0]["exit"]["kind"], "run")
        finally:
            shutil.rmtree(directory, ignore_errors=True)
