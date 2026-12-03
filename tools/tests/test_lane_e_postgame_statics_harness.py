#!/usr/bin/env python3
"""The harness must load the Mewtwo static suite.

PostgameStaticContracts lives in postgameStory.lua and registers when that
file is imported after Contracts exists. The Hall runtime stays a lazy pdz.
A contracts command that never imports the file reports an unknown suite.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMPORTS = ROOT / "tools/harness/dev_imports.lua"
STORY = ROOT / "Source/game/postgameStory.lua"


class PostgameStaticsHarnessTests(unittest.TestCase):
    def test_harness_imports_postgame_story_after_contracts(self):
        text = IMPORTS.read_text(encoding="utf-8")
        story = STORY.read_text(encoding="utf-8")
        self.assertIn('import "dev/contracts"', text)
        self.assertIn('import "game/postgameStory"', text)
        self.assertGreater(text.index('import "game/postgameStory"'), text.index('import "dev/contracts"'))
        tail = story[story.index("PostgameStaticContracts = {}"):]
        self.assertIn("registerStaticContracts()", tail)
        self.assertIn("if Contracts and HarnessBuild and HarnessBuild.enabled then", tail)
        self.assertIn("PostgameStory.boot()", tail)
        run = tail[tail.index("function PostgameStaticContracts.run()"):]
        self.assertIn("tests = {}", run)
        self.assertIn("return report", run)


if __name__ == "__main__":
    unittest.main()
