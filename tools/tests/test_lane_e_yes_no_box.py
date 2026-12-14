"""YES/NO draws the pokered box and places NO on row 10.

GbFont.drawYesNo uses TitleIdle.textBox(14, 7, 4, 3). The cursor is
column 15. YES is row 8 and NO is row 10. Item 2 selects the NO row.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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
        probe = r"""
function import() end
DrawnText = { install = function() end }
playdate = { graphics = {
    kColorWhite = 1, kColorBlack = 0,
    image = { new = function()
        return { draw = function() end, sample = function() return 0 end }
    end },
    pushContext = function() end, popContext = function() end,
    setDrawOffset = function() end, setColor = function() end,
    drawPixel = function() end, fillRect = function() end,
} }
TitleIdle = {
    COL = 20, ROW = 13, CURSOR = ">",
    textBox = function(col, row, innerW, innerH)
        return {col = col, row = row, innerW = innerW, innerH = innerH}
    end,
    glyph = function() return "font", 1 end,
    nextTile = function(_, index) return index + 1, "font", 1 end,
}
dofile(arg[1])
local strings, chars, boxes = {}, {}, {}
function GbFont.drawString(text, col, row)
    strings[#strings + 1] = text .. "," .. col .. "," .. row
end
function GbFont.drawChar(char, col, row)
    chars[#chars + 1] = col .. "," .. row
end
function GbFont.drawBox(box)
    boxes[#boxes + 1] = box.col .. "|" .. box.row .. "|" .. box.innerW .. "|" .. box.innerH
end
local function dump()
    io.write((boxes[1] or "missing") .. "\n")
    io.write((strings[1] or "missing") .. "\n")
    io.write((strings[2] or "missing") .. "\n")
    io.write((chars[1] or "missing") .. "\n")
    strings, chars, boxes = {}, {}, {}
end
GbFont.drawYesNo(1)
dump()
GbFont.drawYesNo(2)
dump()
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "probe.lua"
            path.write_text(probe, encoding="utf-8")
            completed = subprocess.run(
                ["lua5.4", str(path), str(ROOT / "Source/game/gbFont.lua")],
                capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertEqual(completed.stdout.splitlines(), [
            "14|7|4|3",
            "YES,16,8",
            "NO,16,10",
            "15,8",
            "14|7|4|3",
            "YES,16,8",
            "NO,16,10",
            "15,10",
        ])

    def test_save_screen_yes_no_stays_at_column_0(self):
        # SaveTheGame_YesOrNo uses hlcoord 0, 7. The standard box stays at 14, 7.
        # YES_NO has no blank line, so both put NO on the row after YES.
        save = (pokered() / "engine/menus/save.asm").read_text().splitlines()
        window = "\n".join(save[185:193])
        self.assertIn("hlcoord 0, 7", window)
        self.assertIn("lb bc, 8, 1", window)
        screen = (ROOT / "Source/game/saveScreen.lua").read_text()
        self.assertIn("TitleIdle.textBox(0, 7, 4, 3)", screen)
        self.assertIn('saveFitString("YES", 2, 8)', screen)
        self.assertIn('saveFitString("NO", 2, 9)', screen)
        self.assertIn("selectedIndex == 2 and 9 or 8", screen)
        self.assertNotIn("TitleIdle.textBox(14, 7, 4, 3)", screen)


if __name__ == "__main__":
    unittest.main()
