#!/usr/bin/env python3
"""A facing tile past the map edge must not be queried.

Story.tryNameRater runs before the overworld's inside-map check. On the
Celadon Mart elevator, Red stood at (5, 3) facing down. That is the bottom
row. Pressing A asked sourceEventsAt for y=4. Zone:sourceEventsAt asserts
zone coordinate outside bounds, and the runtime died.

tools/notes/lane-e-name-rater-bounds.patch returns before that query.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/game/story.lua"


class NameRaterBoundsTests(unittest.TestCase):
    def test_name_rater_rejects_a_facing_tile_outside_the_map(self):
        text = STORY.read_text(encoding="utf-8")
        body = text.split("function Story.tryNameRater(game, fx, fy)", 1)[1]
        body = body.split("\nfunction ", 1)[0]
        call = body.find("sourceEventsAt(fx, fy)")
        guard = body.find("currentZone.height")
        self.assertNotEqual(call, -1)
        self.assertNotEqual(guard, -1)
        self.assertLess(guard, call)


if __name__ == "__main__":
    unittest.main()
