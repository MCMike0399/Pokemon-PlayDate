#!/usr/bin/env python3
"""Hall Continue must boot before the title press when the harness is on.

ebf208b4 registers PostgameStaticContracts from the harness import and skips
PostgameStory.boot() on that path. A Hall save then continues at
HallOfFame (7, 2) instead of the Pallet fly warp (5, 6). Production still
boots because it has no Contracts object. The harness branch has to boot too.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/game/postgameStory.lua"


class HallContinueBootTests(unittest.TestCase):
    def test_harness_import_boots_before_continue(self):
        story = STORY.read_text(encoding="utf-8")
        marker = "if Contracts and HarnessBuild and HarnessBuild.enabled then"
        tail = story[story.index(marker):]
        branch = tail.split("else", 1)[0]
        self.assertIn("PostgameStory.boot()", branch)


if __name__ == "__main__":
    unittest.main()
