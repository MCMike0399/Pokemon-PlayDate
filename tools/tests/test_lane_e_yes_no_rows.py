"""The shared YES/NO box puts NO on the next row.

pret/pokered af519899 home/yes_no.asm draws YES_NO at hlcoord 14, 7.
PlaceString treats <NEXT> as two rows unless BIT_SINGLE_SPACED_LINES.
YesNoChoice does not set that bit, so YES is row 8 and NO is row 10.
GbFont.drawYesNo currently prints NO on row 9. Landing the note edits
Source/game/gbFont.lua, so E regenerates docs/validation/coverage-current.json.
"""
from tools.tests import _env as host_env

import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / "tools/notes/lane-e-yes-no-rows.patch"
SOURCE = ROOT / "Source/game/gbFont.lua"
POKERED = host_env.pokered_reference()

PROBE = r"""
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
local drawString, drawChar, drawBox = GbFont.drawString, GbFont.drawChar, GbFont.drawBox
function GbFont.drawString(text, col, row)
    strings[#strings + 1] = text .. "," .. col .. "," .. row
end
function GbFont.drawChar(char, col, row)
    chars[#chars + 1] = col .. "," .. row
end
function GbFont.drawBox(box)
    boxes[#boxes + 1] = box.col .. "|" .. box.row .. "|" .. box.innerW .. "|" .. box.innerH
end
local function dump(label)
    io.write(label .. "_BOX|" .. (boxes[1] or "missing") .. "\n")
    io.write(label .. "_YES|" .. (strings[1] or "missing") .. "\n")
    io.write(label .. "_NO|" .. (strings[2] or "missing") .. "\n")
    io.write(label .. "_CURSOR|" .. (chars[1] or "missing") .. "\n")
    strings, chars, boxes = {}, {}, {}
end
GbFont.drawYesNo(1)
dump("YES")
GbFont.drawYesNo(2)
dump("NO")
"""


def fields(path):
    probe = host_env.scratch_file("lane_e_yes_no_rows_probe.lua")
    probe.write_text(PROBE, encoding="utf-8")
    completed = subprocess.run(
        ["lua5.4", str(probe), str(path)],
        capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr or completed.stdout)
    found = {}
    for line in completed.stdout.splitlines():
        key, _, value = line.partition("|")
        found[key] = value
    return found


def assert_rows(case, found):
    case.assertEqual(found["YES_BOX"], "14|7|4|3")
    case.assertEqual(found["YES_YES"], "YES,16,8")
    case.assertEqual(found["YES_NO"], "NO,16,10")
    case.assertEqual(found["YES_CURSOR"], "15,8")
    case.assertEqual(found["NO_NO"], "NO,16,10")
    case.assertEqual(found["NO_CURSOR"], "15,10")


def patched_tree():
    dest = Path(tempfile.mkdtemp(prefix="lane-e-yes-no-rows-"))
    archive = dest / "head.tar"
    subprocess.run(["git", "archive", "HEAD", "-o", str(archive)], cwd=ROOT, check=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(dest, filter="data")
    check = subprocess.run(
        ["git", "apply", "--check", str(NOTE)], cwd=dest, capture_output=True, text=True, check=False)
    if check.returncode != 0:
        # The note is already the landed box. Reverse-check proves the hunks
        # are still those lines, then the live file is the tree.
        reverse = subprocess.run(
            ["git", "apply", "--reverse", "--check", str(NOTE)],
            cwd=ROOT, capture_output=True, text=True, check=False)
        if reverse.returncode != 0:
            raise AssertionError(check.stderr or reverse.stderr or check.stdout)
        return SOURCE
    applied = subprocess.run(
        ["git", "apply", str(NOTE)], cwd=dest, capture_output=True, text=True, check=False)
    if applied.returncode != 0:
        raise AssertionError(applied.stderr or applied.stdout)
    return dest / "Source/game/gbFont.lua"


class YesNoRowTests(unittest.TestCase):
    def test_pokered_yes_no_skips_a_row(self):
        text = (POKERED / "home/text.asm").read_text(encoding="utf-8")
        nxt = text.split("cp '<NEXT>'", 1)[1].split("cp '<LINE>'", 1)[0]
        self.assertIn("ld bc, 2 * SCREEN_WIDTH", nxt)
        self.assertIn("BIT_SINGLE_SPACED_LINES", nxt)
        yes = (POKERED / "home/yes_no.asm").read_text(encoding="utf-8")
        self.assertIn("hlcoord 14, 7", yes.split("InitYesNoTextBoxParameters::", 1)[1].split("YesNoChoicePokeCenter::", 1)[0])
        menu = (POKERED / "engine/menus/text_box.asm").read_text(encoding="utf-8")
        two = menu.split("DisplayTwoOptionMenu:", 1)[1].split("TwoOptionMenu_SaveScreenTiles:", 1)[0]
        self.assertNotIn("BIT_SINGLE_SPACED_LINES", two)
        strings = (POKERED / "data/yes_no_menu_strings.asm").read_text(encoding="utf-8")
        self.assertIn('\tdb   "YES"\n\tnext "NO@"', strings)
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertNotIn("--3way", note)

    def test_live_yes_no_puts_no_on_row_10(self):
        assert_rows(self, fields(SOURCE))

    def test_note_applies_cleanly_and_puts_no_on_row_10(self):
        assert_rows(self, fields(patched_tree()))


if __name__ == "__main__":
    unittest.main()
