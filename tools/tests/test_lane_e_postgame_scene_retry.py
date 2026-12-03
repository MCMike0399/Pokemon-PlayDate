#!/usr/bin/env python3
"""The gift and Mewtwo scenes have to be installed after the event controller.

The harness imports postgameStory in the middle of main, and boot() runs
installScene before HideoutTowerController exists. That call returns without
wrapping advance. A title Continue never reaches the Hall ceremony, so
presentGift and the Mewtwo cry never run. Talking to the scientist or to
Mewtwo pushes an empty event and pops it on the same frame.

HideoutTowerController is imported later. Its load has to retry ensureRuntime
once advance exists.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTROLLER = ROOT / "Source/game/hideoutTowerController.lua"


class PostgameSceneRetryTests(unittest.TestCase):
    def test_controller_load_retries_the_postgame_scene(self):
        text = CONTROLLER.read_text(encoding="utf-8")
        advance = text.split("function HideoutTowerController.advance", 1)[1]
        self.assertIn("PostgameStory.ensureRuntime", advance)


if __name__ == "__main__":
    unittest.main()
