"""A two-line message paints both rows before the box advances.

data/text/text_2.asm:1036 _HurtItselfText
    text "It hurt itself in"
    line "its confusion!"
data/text/text_3.asm:6 _WouldYouLikeToSaveText
    text "Would you like to"
    line "SAVE the game?"

The Sabrina clip showed a blank second row. The host reveal of the current
Dialog:draw still paints row 16 before currentLine moves. The bisect is
tools/notes/lane-e-two-line-box.md: no commit between 066d668a and fafc40fd
changes this drawer.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIALOG = ROOT / "Source/ui/dialog.lua"
SAVE = ROOT / "Source/game/saveScreen.lua"

PROBE = r'''
function import() end
function Class(name)
    local t = {}
    _G[name] = t
    return t
end
playdate = {
    graphics = {
        kColorWhite = 1,
        getFont = function() return {} end,
        getDrawOffset = function() return 0, 0 end,
        setDrawOffset = function() end,
        setColor = function() end,
        fillRect = function() end,
    },
    kButtonA = 1,
    buttonIsPressed = function() return false end,
    buttonJustPressed = function() return false end,
}
GameOptions = { textSpeed = function() return "FAST" end }
SourceText = {
    nextBoundary = function(text, index)
        if index >= #text then return #text end
        return (utf8.offset(text, 2, index + 1) or (#text + 1)) - 1
    end,
}
GbFont = { drawBox = function() end, drawString = function() end, drawChar = function() end }
TitleIdle = { textBox = function() return {} end }

dofile(os.getenv("DIALOG_LUA"))

local function drawn_rows()
    local draws = {}
    GbFont.drawString = function(text, col, row)
        draws[#draws + 1] = { text = text, row = row }
    end
    Dialog:draw(false)
    local row14, row16
    for _, draw in ipairs(draws) do
        if draw.row == 14 then row14 = draw.text end
        if draw.row == 16 then row16 = draw.text end
    end
    return row14, row16
end

local samples = {
    { "It hurt itself in its confusion!", "It hurt itself in", "its confusion!" },
    { "You earned the\nMARSHBADGE!", "You earned the", "MARSHBADGE!" },
    { "Would you like to\nSAVE the game?", "Would you like to", "SAVE the game?" },
}
for _, sample in ipairs(samples) do
    local text, want1, want2 = sample[1], sample[2], sample[3]
    local pages = Dialog.paginate(text)
    assert(#pages == 1, "page count for " .. text)
    assert(pages[1] == want1 .. "\n" .. want2, "page text " .. pages[1])
    Dialog:init()
    Dialog:show({ text })
    local saw = false
    for _ = 1, 40 do
        Dialog:update()
        local row14, row16 = drawn_rows()
        if row14 == want1 and row16 == want2 then
            saw = true
            assert(Dialog.currentLine == 1, "advanced before both rows of " .. want2)
            assert(Dialog.isActive, "closed before both rows of " .. want2)
            break
        end
        Dialog:handleInput()
        assert(Dialog.currentLine == 1, "turned the page before both rows of " .. want2)
    end
    assert(saw, "never drew both rows of " .. text)
    print("ok " .. want2)
end
'''


def lua_bin():
    for candidate in (
        os.environ.get("LUA"),
        "/tmp/lua54/bin/lua5.4",
        "/tmp/lua54/bin/lua",
        "/tmp/lua-5.4.7/src/lua",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError("lua 5.4 is required to reveal a two-line page")


class TwoLineBoxTests(unittest.TestCase):
    def test_two_line_page_is_drawn_before_the_box_advances(self):
        save = SAVE.read_text()
        self.assertIn('saveFitString("Would you like to", 1, 14)', save)
        self.assertIn('saveFitString("SAVE the game?", 1, 16)', save)
        with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as handle:
            handle.write(PROBE)
            path = handle.name
        env = os.environ.copy()
        env["DIALOG_LUA"] = str(DIALOG)
        result = subprocess.run(
            [lua_bin(), path], cwd=ROOT, check=False, capture_output=True, text=True, env=env
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok its confusion!", result.stdout)
        self.assertIn("ok MARSHBADGE!", result.stdout)
        self.assertIn("ok SAVE the game?", result.stdout)
