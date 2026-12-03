"""HM01 Cut is missing from the battle move table.

pret/pokered af519899 data/moves/moves.asm defines CUT as a normal
damage move: power 50, accuracy 95, PP 30, no additional effect.
Source/data/machineData.lua teaches hm01 as move "cut", and
LearningState reads moveData[move].name. moveData has no CUT row, so
learning or selecting that move has no definition. Fly, Surf, Strength,
and Flash are absent the same way; this check is only HM01.
"""

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CUT_LINE = "\tmove CUT,          NO_ADDITIONAL_EFFECT,        50, NORMAL,        95, 30"


def pokered():
    reference = os.environ.get("POKERED_REFERENCE_DIR")
    if not reference:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    return Path(reference)


class CutMoveTests(unittest.TestCase):
    def test_hm01_cut_is_a_normal_physical_move(self):
        moves = (pokered() / "data/moves/moves.asm").read_text().splitlines()
        self.assertEqual([line for line in moves if line.strip().startswith("move CUT,")], [CUT_LINE])
        text = (ROOT / "Source/battle/moves.lua").read_text()
        start = text.find("\n    cut = function()")
        self.assertGreater(start, 0, "moveData has no cut row. Apply tools/notes/lane-e-cut.patch")
        row = text[start:text.find("\n    end,", start)]
        self.assertIn('name = "CUT"', row)
        self.assertIn('type = "normal"', row)
        self.assertIn('category = "physical"', row)
        self.assertIn("power = 50", row)
        self.assertIn("accuracy = 95", row)
        self.assertIn("pp = 30", row)
        self.assertNotIn("skyUppercut", row)
        machines = (ROOT / "Source/data/machineData.lua").read_text()
        self.assertIn('hm01={move="cut"', machines)
        note = (ROOT / "tools/notes/lane-e-cut.patch").read_text()
        self.assertIn('name = "CUT"', note)
        self.assertIn("docs/validation/coverage-current.json", note)


if __name__ == "__main__":
    unittest.main()
