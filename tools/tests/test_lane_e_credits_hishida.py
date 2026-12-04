#!/usr/bin/env python3
"""SPECIAL THANKS must draw TATSUYA HISHIDA in full.

pret/pokered af519899:

- engine/movie/credits.asm Credits starts PlaceString at hlcoord 9, 6.
  The first byte of each credit is a signed indent (ld c, a / ld b, -1 /
  add hl, bc). The next credit is two rows down.
- data/credits/credits_text.asm CredHishida is db -7, "TATSUYA HISHIDA@".
  Column 9 + (-7) is column 2. Fifteen glyphs occupy columns 2 through 16,
  all inside the 20-column screen.
- data/credits/credits_order.asm pairs CRED_SPECIAL, CRED_HISHIDA,
  CRED_SAKAI, then CRED_TEXT_FADE.

EndgameStory.creditsLine falls back to column 9 when the name is missing
from CREDIT_COLUMN. Columns 9 through 23 run past the screen, so HIDA is
not drawn. This test is red on that tree. It does not skip.
"""

import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POKERED = Path(os.environ.get("POKERED_REFERENCE_DIR") or os.environ.get("POKERED") or "/tmp/pokemon-host/pokered")
TEXT_ASM = POKERED / "data/credits/credits_text.asm"
ORDER_ASM = POKERED / "data/credits/credits_order.asm"
CREDITS_ASM = POKERED / "engine/movie/credits.asm"
STORY = ROOT / "Source/data/endgame/story.json"
SCREEN_COLUMNS = 20

PROBE = r"""
function import() end
json = {decodeFile = function() return {glyphs = {["é"] = {rows = {"........"}}}} end}
playdate = {graphics = {}}
dofile("Source/game/titleIdle.lua")
dofile("Source/game/sourceText.lua")
dofile("Source/game/endgameStory.lua")
local lines = {"SPECIAL THANKS", "TATSUYA HISHIDA", "YASUHIRO SAKAI"}
local cells = EndgameStory.creditsCells({phase = "fade", lines = lines})
for index, line in ipairs(lines) do
    local placed = EndgameStory.creditsLine(line, index, "text")
    io.write(string.format("LINE|%s|%d|%d\n", line, placed.col, placed.row))
end
for _, glyph in ipairs(cells.glyphs) do
    io.write(string.format("GLYPH|%d|%s|%d\n", glyph.row, glyph.char, glyph.col))
end
io.write("WINDOW " .. tostring(cells.window) .. "\n")
"""


def lua_bin():
    chosen = os.environ.get("LUA")
    if chosen:
        return chosen
    for candidate in ("/tmp/lua54/bin/lua5.4", "/tmp/lua54/bin/lua", "/tmp/lua-5.4.7/src/lua"):
        if os.path.isfile(candidate):
            return candidate
    raise RuntimeError("lua 5.4 is not installed")


def require_reference():
    missing = [str(path) for path in (TEXT_ASM, ORDER_ASM, CREDITS_ASM) if not path.is_file()]
    if missing:
        raise RuntimeError("pokered af519899 credits sources missing: " + ", ".join(missing))


def hishida_indent():
    require_reference()
    body = TEXT_ASM.read_text(encoding="utf-8")
    match = re.search(r"CredHishida:\s*\n\s*db\s+(-?\d+),\s*\"([^\"]+)@\"", body)
    if not match:
        raise RuntimeError("CredHishida is not in data/credits/credits_text.asm")
    return int(match.group(1)), match.group(2)


class CreditsHishidaTests(unittest.TestCase):
    def test_tatsuya_hishida_renders_inside_the_screen(self):
        indent, name = hishida_indent()
        self.assertEqual((indent, name), (-7, "TATSUYA HISHIDA"))
        credits = CREDITS_ASM.read_text(encoding="utf-8")
        place = credits.split("Credits:", 1)[1].split(".nextCreditsCommand", 1)[0]
        self.assertIn("hlcoord 9, 6", place)
        order = ORDER_ASM.read_text(encoding="utf-8")
        self.assertIn("CRED_SPECIAL, CRED_HISHIDA, CRED_SAKAI, CRED_TEXT_FADE", order)
        story = STORY.read_text(encoding="utf-8")
        self.assertIn('"TATSUYA HISHIDA"', story)
        self.assertLess(story.index('"SPECIAL THANKS"'), story.index('"TATSUYA HISHIDA"'))

        completed = subprocess.run(
            [lua_bin(), "-e", PROBE], cwd=ROOT, check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        lines = {}
        glyphs = []
        window = None
        for line in completed.stdout.splitlines():
            if line.startswith("LINE|"):
                text, col, row = line.split("|")[1:]
                lines[text] = (int(col), int(row))
            elif line.startswith("GLYPH|"):
                row, char, col = line.split("|")[1:]
                glyphs.append((int(row), char, int(col)))
            elif line.startswith("WINDOW "):
                window = int(line.split()[1])
        expected_col = 9 + indent
        self.assertEqual(lines["SPECIAL THANKS"], (3, 6))
        self.assertEqual(lines["YASUHIRO SAKAI"], (3, 10))
        self.assertEqual(lines[name], (expected_col, 8),
                         "PlaceString column is hlcoord 9, 6 plus the CredHishida indent")
        shown = [(char, col) for row, char, col in glyphs if row == 8]
        self.assertEqual("".join(char for char, _ in shown), name)
        self.assertIsNotNone(window)
        self.assertGreaterEqual(window, SCREEN_COLUMNS)
        off = [(char, col) for char, col in shown if col < 0 or col >= SCREEN_COLUMNS or col >= window]
        self.assertEqual(off, [], "TATSUYA HISHIDA is clipped: " + " ".join(
            f"{char}@{col}" for char, col in off))


if __name__ == "__main__":
    unittest.main()
