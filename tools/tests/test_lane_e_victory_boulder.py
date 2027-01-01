#!/usr/bin/env python3
"""Victory Road 2F boulder 3 follows its toggle.

Pokered places boulder 3 at (23, 16). That is the boulder the 3F hole
reveals, and the one pushed west onto the switch at (9, 16). Route 23
still sets TOGGLE_VICTORY_ROAD_2F_BOULDER, and that flag hides
objects:13 until the hole clears it. The 3F hole boulder, objects:10,
stays tied to its own toggle.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/game/endgameStory.lua"
HIDE = '["pokered:VICTORY_ROAD_2F:objects:13"]'
HOLE = '["pokered:VICTORY_ROAD_3F:objects:10"]'


def visibility(text):
    start = text.index("local VISIBILITY <const> = {")
    end = text.index("\n}", start)
    return text[start:end]


class VictoryBoulderTests(unittest.TestCase):
    def test_puzzle_boulder_hides_on_the_route_23_toggle(self):
        text = STORY.read_text()
        self.assertIn(HIDE, visibility(text))
        self.assertIn('id = "TOGGLE_VICTORY_ROAD_2F_BOULDER", equals = false', visibility(text))
        self.assertIn("TOGGLE_VICTORY_ROAD_2F_BOULDER", text)
        self.assertIn("setQuestFlag(data.route23.hide_toggle, true)", text)
        self.assertIn('"pokered:VICTORY_ROAD_2F:objects:13"', text)

    def test_hole_boulder_stays_on_its_own_toggle(self):
        body = visibility(STORY.read_text())
        self.assertIn(HOLE, body)
        self.assertIn("TOGGLE_VICTORY_ROAD_3F_BOULDER", body)


if __name__ == "__main__":
    unittest.main()
