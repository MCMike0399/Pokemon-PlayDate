"""A Hall continue leaves the champion trainer bit set.

EVENT_BEAT_CHAMPION_RIVAL is cleared for the rematch. The battle itself
keys off pokered:CHAMPIONS_ROOM:objects:1. Lorelei's room clears that
stale bit before her after-text can play. The champion room does not,
so trainerPlan emits the after-text and never the trainer step.

The live Charmander reload stood on Champions Room (6, 3), quest flag
false, trainer bit true, in the rival's after-text. The change is
tools/notes/lane-e-champion-rematch.patch. This test fails until that
patch is in Source/game/endgameStory.lua.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STORY = ROOT / "Source/game/endgameStory.lua"
PATCH = ROOT / "tools/notes/lane-e-champion-rematch.patch"
CLEAR = "game.session:setTrainerDefeated(data.champion.id, false)"


class ChampionRematchTests(unittest.TestCase):
    def test_patch_clears_the_bit_before_the_champion_script(self):
        patch = PATCH.read_text(encoding="utf-8")
        self.assertIn(CLEAR, patch)
        self.assertIn("pokered:CHAMPIONS_ROOM", patch)

    def test_champion_room_clears_a_stale_trainer_bit_before_dispatch(self):
        source = STORY.read_text(encoding="utf-8")
        check = source.split("function EndgameStory.check", 1)[1].split("\nfunction", 1)[0]
        branch = check.split('currentZone.stableID == "pokered:CHAMPIONS_ROOM"', 1)[1]
        branch = branch.split("for _, room in ipairs(data.elite_four)", 1)[0]
        self.assertIn(
            CLEAR,
            branch,
            "Clear the champion trainer bit before the rematch script. "
            "Apply tools/notes/lane-e-champion-rematch.patch",
        )
        self.assertLess(branch.index(CLEAR), branch.index("SourceEvents.dispatch"))


if __name__ == "__main__":
    unittest.main()
