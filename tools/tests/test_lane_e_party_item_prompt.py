"""The in-battle item prompt is pokered's two-line party menu text.

data/text/text_2.asm:1365 _PartyMenuItemUseText
    text "Use item on which"
    line "#MON?"
data/text/text_2.asm:1375 _PartyMenuUseTMText
    text "Use TM on which"
    line "#MON?"

The message box has 18 interior columns (1 through 18). "Use on which
POKEMON?" is 21 tiles. Column 18 is M, the O lands on the right border,
and the N is past it, which is the clipped "Use on which POKEMO".

The handoff is tools/notes/lane-e-party-item-prompt.patch.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class PartyItemPromptTests(unittest.TestCase):
    def test_item_use_prompt_is_two_lines_inside_the_box(self):
        clipped = "Use on which POKEMON?"
        self.assertEqual(len(clipped), 21)
        self.assertEqual(clipped[17], "M")
        self.assertEqual(clipped[18], "O")
        self.assertEqual(clipped[19], "N")
        self.assertLessEqual(len("Use item on which"), 18)
        self.assertLessEqual(1 + len("MON?"), 18)
        bag = (ROOT / "Source/game/bagState.lua").read_text()
        self.assertNotIn('prompt = "Use on which POKEMON?"', bag)
        self.assertNotIn('prompt="Use on which POKEMON?"', bag)
        self.assertIn('"Use item on which\\n#MON?"', bag)
        self.assertIn('"Use TM on which\\n#MON?"', bag)
        party = (ROOT / "Source/game/partyState.lua").read_text()
        draw = party.split("function PartyState:drawPartyList", 1)[1].split("\nfunction ", 1)[0]
        else_body = draw.split("else", 1)[1]
        self.assertIn('partyFitChar("PK", 1, 16)', else_body)
        self.assertIn('partyFitString(row2:sub(2), 2, 16)', else_body)
