"""The second Hall of Fame commit has no false-to-true flag.

PostgameStory.checkHall runs only because TOGGLE_CERULEAN_CAVE_GUY is
already set. The hall plan writes that same flag true and clears the
Indigo range. GameSession:transact rejects the commit when every guarded
write is already true or is a reset.

The live Charmander rematch reached the credits in the Hall of Fame and
then failed: domain/gameSession.lua:382: guarded one-time completion
flag required. The change is tools/notes/lane-e-hall-rematch-commit.patch.
This test fails until that clear is in Source/game/postgameStory.lua.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/game/postgameStory.lua"
PATCH = ROOT / "tools/notes/lane-e-hall-rematch-commit.patch"
CLEAR = "game.session:setQuestFlag(caveHide, false)"


class HallRematchCommitTests(unittest.TestCase):
    def test_patch_clears_the_cave_guard_before_the_rematch_plan(self):
        patch = PATCH.read_text(encoding="utf-8")
        self.assertIn(CLEAR, patch)
        self.assertIn("PostgameStory.checkHall", patch)

    def test_rematch_entry_clears_the_cave_guard_before_dispatch(self):
        source = STORY.read_text(encoding="utf-8")
        body = source.split("function PostgameStory.checkHall", 1)[1].split("\nfunction", 1)[0]
        self.assertIn(
            CLEAR,
            body,
            "Clear TOGGLE_CERULEAN_CAVE_GUY before the rematch hall plan. "
            "Apply tools/notes/lane-e-hall-rematch-commit.patch",
        )
        self.assertLess(body.index(CLEAR), body.index("SourceEvents.dispatch"))


if __name__ == "__main__":
    unittest.main()
