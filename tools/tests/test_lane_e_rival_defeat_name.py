"""The Silph rival's defeat line names the rival, not a second copy of BLUE.

data/text/text_2.asm:875 _TrainerDefeatedText
    text "<PLAYER> defeated"
    line "@"
    text_ram wTrainerName
    text "!"
engine/battle/get_trainer_name.asm GetTrainerName_ copies wRivalName for
RIVAL1, RIVAL2, and RIVAL3. Silph Co. 7F object 9 is OPP_RIVAL2
(scripts/SilphCo7F.asm) and SPRITE_BLUE.

The Nov 27 rival clip at 01:04 reads "BLUE defeated BLUE!".
artifacts/lane-j/saves is not on this disk, so the saved rival name was not
read. The live Silph trainer record is the constant name = "BLUE"
(Source/game/hideoutTowerContent.lua), and FieldBattle.construct passes
npc.name straight into Battle. A player named BLUE therefore produces
"BLUE defeated BLUE!" even when title.rivalName is not BLUE.

The handoff is tools/notes/lane-e-rival-defeat-name.patch.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def slice_function(text, signature):
    start = text.index(signature)
    rest = text[start + len(signature):]
    end = rest.find("\nfunction ")
    if end < 0:
        end = len(rest)
    return text[start:start + len(signature) + end]


class RivalDefeatNameTests(unittest.TestCase):
    def test_silph_rival_defeat_uses_the_rival_name(self):
        construct = slice_function(
            (ROOT / "Source/game/fieldBattle.lua").read_text(),
            "function FieldBattle.construct",
        )
        attach = slice_function(
            (ROOT / "Source/game/trainerEvents.lua").read_text(),
            "function TrainerEvents:attachBattle",
        )
        # RIVAL2's displayed name is wRivalName, not the constant BLUE and
        # not <PLAYER>. attachBattle must accept that same name or the
        # battle is rejected as the wrong trainer.
        self.assertIn("Story.rivalName(plan.game)", construct)
        self.assertIn('sprite == "SPRITE_BLUE"', construct)
        self.assertIn("Story.rivalName(owners[self].game)", attach)
        self.assertIn('sprite_source == "SPRITE_BLUE"', attach)
        win = (ROOT / "Source/battle/battle.lua").read_text()
        self.assertIn('self:say(playerName .. " defeated\\n" .. self.trainerName .. "!")', win)
