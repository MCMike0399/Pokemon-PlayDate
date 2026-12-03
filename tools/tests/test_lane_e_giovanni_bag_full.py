#!/usr/bin/env python3
"""A full bag after Giovanni must finish on the gym no-room line.

pret/pokered text/ViridianGym.asm _ViridianGymGiovanniTM27NoRoomText is
"You do not have space for this!". data/endgame/story.json already has
that label. It does not have _PokemartItemBagFullText.

Source/game/endgameStory.lua trainerPlan queues the gym line and also
sets status bag-full. EventState:commit then calls failureDialogue,
which asks EndgameStory.text for _PokemartItemBagFullText. That assert
kills the reward. This test fails until
tools/notes/lane-e-giovanni-bag-full.patch is applied.
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/game/endgameStory.lua"
DATA = ROOT / "Source/data/endgame/story.json"
PATCH = ROOT / "tools/notes/lane-e-giovanni-bag-full.patch"


def full_bag_else(source):
    branch = source.split("if observation.can_add and observation.can_add[item] then", 1)[1]
    branch = branch.split("return plan", 1)[0]
    return branch.split("else", 1)[1]


class GiovanniBagFullTest(unittest.TestCase):
    def test_note_drops_the_bag_full_status(self):
        patch = PATCH.read_text(encoding="utf-8")
        self.assertIn('-            plan.status = "bag-full"', patch)
        self.assertIn("row.reward_full", patch)
        self.assertNotIn('+            plan.status = "bag-full"', patch)

    def test_full_bag_finishes_on_the_gym_no_room_line(self):
        story = json.loads(DATA.read_text(encoding="utf-8"))
        self.assertIn("_ViridianGymGiovanniTM27NoRoomText", story["texts"])
        self.assertNotIn("_PokemartItemBagFullText", story["texts"])
        else_body = full_bag_else(STORY.read_text(encoding="utf-8"))
        self.assertIn("row.reward_full", else_body)
        self.assertNotIn(
            'plan.status = "bag-full"',
            else_body,
            "A full bag after Giovanni queues _ViridianGymGiovanniTM27NoRoomText. "
            "status bag-full then asks for _PokemartItemBagFullText, which is not "
            "in the endgame text table, and EndgameStory.text asserts. "
            "Apply tools/notes/lane-e-giovanni-bag-full.patch",
        )


if __name__ == "__main__":
    unittest.main()
