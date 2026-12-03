"""YES/NO is the pokered box at column 14, row 7.

pret/pokered af519899 home/yes_no.asm InitYesNoTextBoxParameters places
the border at hlcoord 14, 7 and the cursor at lb bc, 8, 15 (Y then X).
data/yes_no_menu_strings.asm YES_NO_MENU is two_option_menu 4, 3, FALSE,
so TextBoxBorder draws a 6 by 5 tile frame. two_option_menu sets
single-spaced lines, so YES is row 8 and NO is row 9, both at column 16.
The current menu item starts at 0, which is YES. B chooses the second
item. The live menu is still a system-font rect with a triangle cursor.
"""

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATCH = ROOT / "tools/notes/lane-e-yes-no-box.patch"


def pokered():
    reference = os.environ.get("POKERED_REFERENCE_DIR")
    if not reference:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    return Path(reference)


class YesNoBoxTests(unittest.TestCase):
    def test_pokered_box_is_column_14_row_7_and_defaults_to_yes(self):
        yes_no = (pokered() / "home/yes_no.asm").read_text().splitlines()
        self.assertEqual(yes_no[16], "\thlcoord 14, 7")
        self.assertEqual(yes_no[17], "\tlb bc, 8, 15")
        strings = (pokered() / "data/yes_no_menu_strings.asm").read_text().splitlines()
        self.assertEqual(strings[9], "\ttwo_option_menu 4, 3, FALSE, .YesNoMenu")
        self.assertEqual(strings[23], ".YesNoMenu:")
        self.assertIn('"YES"', strings[24])
        self.assertIn('"NO@"', strings[25])
        menu = (ROOT / "Source/ui/menu.lua").read_text()
        show = menu.split("function BattleMenu:show", 1)[1].split("function BattleMenu:", 1)[0]
        self.assertIn("self.selectedIndex = 1", show)
        buttons = menu.split("function BattleMenu:handleInput", 1)[1].split("function BattleMenu:", 1)[0]
        self.assertIn("kButtonB", buttons)
        self.assertIn("self.onCancel()", buttons)

    def test_live_yes_no_uses_the_tile_box_and_the_cursor_column(self):
        font = (ROOT / "Source/game/gbFont.lua").read_text()
        draw = font.split("function GbFont.drawYesNo", 1)
        self.assertEqual(len(draw), 2, "GbFont.drawYesNo is missing")
        body = draw[1].split("\nfunction ", 1)[0]
        self.assertIn("TitleIdle.textBox(14, 7, 4, 3)", body)
        self.assertIn("GbFont.drawChar(TitleIdle.CURSOR, 15, row)", body)
        self.assertIn('GbFont.drawString("YES", 16, 8)', body)
        self.assertIn('GbFont.drawString("NO", 16, 9)', body)
        self.assertIn("selectedIndex == 2 and 9 or 8", body)
        menu = (ROOT / "Source/ui/menu.lua").read_text()
        drawn = menu.split("function BattleMenu:draw", 1)[1].split("function BattleMenu:", 1)[0]
        self.assertIn('self.options[1] == "YES"', drawn)
        self.assertIn('self.options[2] == "NO"', drawn)
        self.assertIn("GbFont.drawYesNo(self.selectedIndex)", drawn)
        self.assertNotIn("MallocPoolSize", (ROOT / "tools/notes/lane-e-yes-no-box.patch").read_text())


if __name__ == "__main__":
    unittest.main()
