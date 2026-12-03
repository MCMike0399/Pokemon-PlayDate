"""The bag balance still draws a system-font dollar sign.

pret/pokered af519899 charmap.asm puts the money sign at $f0. TitleIdle
already maps ¥ to tile 112, and the mart, trainer card, and prize text
use it. BagState:draw still prints "$" through gfx.drawText.
"""

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def pokered():
    reference = os.environ.get("POKERED_REFERENCE_DIR")
    if not reference:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    return Path(reference)


class BagYenTests(unittest.TestCase):
    def test_charmap_money_sign_is_f0(self):
        charmap = (pokered() / "constants/charmap.asm").read_text().splitlines()
        money = [line for line in charmap if "charmap \"¥\"" in line]
        self.assertEqual(money, ["\tcharmap \"¥\",         $f0"])
        idle = (ROOT / "Source/game/titleIdle.lua").read_text()
        self.assertIn('["¥"] = 0xf0 - 0x80', idle)

    def test_bag_balance_uses_the_yen_tile(self):
        bag = (ROOT / "Source/game/bagState.lua").read_text()
        draw = bag.split("function BagState:draw", 1)[1].split("function BagState:", 1)[0]
        self.assertNotIn('"$"', draw)
        self.assertIn('GbFont.drawMoneyRight("¥"', draw)
        note = (ROOT / "tools/notes/lane-e-bag-yen.patch").read_text()
        self.assertIn('GbFont.drawMoneyRight("¥"', note)
        self.assertNotIn("MallocPoolSize", note)


if __name__ == "__main__":
    unittest.main()
