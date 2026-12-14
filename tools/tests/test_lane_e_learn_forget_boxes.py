#!/usr/bin/env python3
"""Learn and forget boxes still miss the pokered screen.

pret/pokered af519899:

- data/text_boxes.asm MESSAGE_BOX is columns 0–19, rows 12–17. Text is
  column 1, rows 14 and 16, in the GB font. cont, para and prompt put ▼
  at column 18, row 16. done does not.
- engine/pokemon/learn_move.asm TryingToLearn opens YES/NO at
  hlcoord 14, 7 (two_option_menu 4, 3). YES is row 8, NO is row 10, and
  the cursor is a solid ▶ in column 15.
- The forget list is hlcoord 4, 7, b=4, c=14. Names only, cursor column 5.
- LearnMove prints over SaveScreenTilesToBuffer1. The field stays.

This fails on live Source. tools/notes/lane-e-learn-forget-boxes.patch
is checked with git apply --check and no --3way, then applied in a temp
tree. Landing it edits Source, so E regenerates
docs/validation/coverage-current.json. MallocPoolSize stays 16645684.
"""
from tools.tests import _env as host_env

import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "Source/game/learningState.lua"
DIALOG = ROOT / "Source/ui/dialog.lua"
NOTE = ROOT / "tools/notes/lane-e-learn-forget-boxes.patch"
POKERED = host_env.pokered_reference()

PROBE = r"""
justPressed = false
held = false
playdate = {
  graphics = {
    kColorWhite = 1, kColorBlack = 0,
    getFont = function() return { getHeight = function() return 16 end, getLeading = function() return 0 end } end,
    getSystemFont = function()
      systemFont = systemFont + 1
      return { getHeight = function() return 16 end, getLeading = function() return 0 end }
    end,
    setFont = function() end,
    setColor = function() end,
    setDrawOffset = function() end,
    getDrawOffset = function() return 0, 0 end,
    fillRect = function(x, y, w, h) rects[#rects + 1] = {x, y, w, h} end,
    drawRect = function() end,
    clear = function() clears = clears + 1 end,
    sprite = { addDirtyRect = function() end },
  },
  kButtonA = 1, kButtonB = 2,
  buttonJustPressed = function() return justPressed end,
  buttonIsPressed = function() return held end,
}
function import() end
function Class(name)
  local cls = {}
  cls.__index = cls
  function cls:extends(parent) cls.super = parent return cls end
  setmetatable(cls, { __call = function(_, ...)
    local instance = setmetatable({}, cls)
    if instance.init then instance:init(...) end
    return instance
  end })
  _G[name] = cls
  return cls
end
Class("State")
function State:init(name) self.name = name end
Class("BattleMenu")
function BattleMenu:init() self.options = {} self.selectedIndex = 1 self.isActive = false end
function BattleMenu:show(options, onSelect, onCancel)
  self.options = options
  self.selectedIndex = 1
  self.isActive = true
  self.onSelect = onSelect
  self.onCancel = onCancel
end
function BattleMenu:hide() self.isActive = false end
function BattleMenu:draw(x, y, w, h)
  if not self.isActive then return end
  menus[#menus + 1] = {x, y, w, h, table.concat(self.options, "|")}
end
function BattleMenu:handleInput() end
SourceTextFont = {
  paginate = function(text) return {text} end,
  draw = function() systemDraw = systemDraw + 1 end,
}
SourceText = { nextBoundary = function(line, index) return (utf8.offset(line, 2, index + 1) or (#line + 1)) - 1 end }
clears, systemFont, systemDraw = 0, 0, 0
rects, menus, boxes, strings, chars, fits = {}, {}, {}, {}, {}, {}
TitleIdle = { COL = 20, ROW = 13, CURSOR = "\u{25B6}" }
function TitleIdle.textBox(col, row, innerW, innerH)
  return {
    col = col, row = row, innerW = innerW, innerH = innerH,
    x = col * 20, y = row * 13, w = (innerW + 2) * 20, h = (innerH + 2) * 13,
  }
end
GbFont = {}
function GbFont.drawBox(box) boxes[#boxes + 1] = box end
function GbFont.drawString(text, col, row) strings[#strings + 1] = {text, col, row} end
function GbFont.drawChar(char, col, row) chars[#chars + 1] = {char, col, row} end
function GbFont.drawFitString(text, col, row) fits[#fits + 1] = {text, col, row} end
function GbFont.drawFitChar(char, col, row) chars[#chars + 1] = {char, col, row} end
NamingScreen = {}
function NamingScreen.yesNoBox()
  return {
    box = TitleIdle.textBox(14, 7, 4, 3),
    cursorCol = 15, textCol = 16, yesRow = 8, noRow = 10,
  }
end
moveData = {
  bubble = {name = "BUBBLE", maxPP = 30},
  bide = {name = "BIDE", maxPP = 10},
  tackle = {name = "TACKLE", maxPP = 35},
  tailWhip = {name = "TAIL WHIP", maxPP = 30},
  withdraw = {name = "WITHDRAW", maxPP = 40},
}
dofile(arg[1])
dofile(arg[2])
local function reset()
  clears, systemFont, systemDraw = 0, 0, 0
  rects, menus, boxes, strings, chars, fits = {}, {}, {}, {}, {}, {}
end
local function boxLine(label, col, row)
  local box
  for _, item in ipairs(boxes) do
    if col == nil or (item.col == col and item.row == row) then box = item break end
  end
  if not box then io.write(label .. "|missing\n") return end
  io.write(string.format("%s|%d|%d|%d|%d\n", label, box.col, box.row, box.innerW, box.innerH))
end
local function arrowCount()
  local n = 0
  for _, item in ipairs(chars) do
    if item[1] == "\u{25B6}" then else
      if item[1] == "\u{25BC}" and item[2] == 18 and item[3] == 16 then n = n + 1 end
    end
  end
  return n
end
local learning = LearningState({})
learning.active = true
learning.visit = 1
learning.pokemon = {
  name = "SQUIRTLE",
  moves = {"bide", "tackle", "tailWhip", "withdraw"},
  pp = {bide = 10, tackle = 35, tailWhip = 30, withdraw = 40},
}
learning.pendingMove = "bubble"
learning.results = {}
learning:showAsk()
reset()
learning:draw()
boxLine("ASK")
local row1, row2 = "missing", "missing"
for _, item in ipairs(strings) do
  if item[2] == 1 and item[3] == 14 then row1 = item[1] end
  if item[2] == 1 and item[3] == 16 then row2 = item[1] end
end
io.write("ASK_TEXT|" .. row1 .. "|" .. row2 .. "\n")
io.write("ASK_ARROW|" .. arrowCount() .. "\n")
io.write("ASK_SYSTEM|" .. systemFont .. "\n")
io.write("ASK_CLEAR|" .. clears .. "\n")
learning.askPage = #learning.askPages
learning.menu.isActive = true
learning.menu.selectedIndex = 1
reset()
learning:draw()
io.write("DONE_ARROW|" .. arrowCount() .. "\n")
boxLine("YESBOX", 14, 7)
local yes, no, cursor = "missing", "missing", "missing"
for _, item in ipairs(fits) do
  if item[1] == "YES" then yes = item[2] .. "," .. item[3] end
  if item[1] == "NO" then no = item[2] .. "," .. item[3] end
end
for _, item in ipairs(chars) do
  if item[2] == 15 then cursor = item[1] .. "," .. item[2] .. "," .. item[3] end
end
io.write("YES|" .. yes .. "\n")
io.write("NO|" .. no .. "\n")
io.write("CURSOR|" .. cursor .. "\n")
io.write("YES_CLEAR|" .. clears .. "\n")
learning:showReplacement()
reset()
learning:draw()
boxLine("LIST", 4, 7)
local name, listCursor, pp = "missing", "missing", 0
for _, item in ipairs(strings) do
  if item[2] == 6 and item[3] == 8 then name = item[1] end
  if item[1]:find("/", 1, true) then pp = pp + 1 end
end
for _, item in ipairs(chars) do
  if item[2] == 5 and item[3] == 8 then listCursor = item[1] end
end
for _, menu in ipairs(menus) do
  if menu[5]:find("/", 1, true) then pp = pp + 1 end
end
io.write("LIST_NAME|" .. name .. "\n")
io.write("LIST_CURSOR|" .. listCursor .. "\n")
io.write("LIST_PP|" .. pp .. "\n")
io.write("LIST_CLEAR|" .. clears .. "\n")
reset()
learning:message({"SQUIRTLE\ndid not learn", "did not learn\nBUBBLE!"}, "declined")
local line = learning.dialog.lines[1]
learning.dialog.charIndex = #line
learning.dialog.blinkTimer = 0
learning:draw()
io.write("MSG_ARROW|" .. arrowCount() .. "\n")
io.write("MSG_CLEAR|" .. clears .. "\n")
"""


def run_probe(dialog_path, learning_path):
    probe = host_env.scratch_file("lane_e_learn_boxes_probe.lua")
    probe.write_text(PROBE)
    return subprocess.run(
        ["lua5.4", str(probe), str(dialog_path), str(learning_path)],
        cwd=ROOT, capture_output=True, text=True, check=False)


def fields(completed):
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    found = {}
    for line in completed.stdout.splitlines():
        key, _, value = line.partition("|")
        found[key] = value
    return found


def assert_pokered_screen(case, found):
    case.assertEqual(found["ASK"], "0|12|18|4", "MESSAGE_BOX rows 12-17")
    case.assertEqual(found["ASK_TEXT"], "SQUIRTLE is|trying to learn")
    case.assertEqual(found["ASK_ARROW"], "1", "cont places ▼ at column 18 row 16")
    case.assertEqual(found["ASK_SYSTEM"], "0", "the learn box uses the GB font")
    case.assertEqual(found["ASK_CLEAR"], "0", "the field stays behind the box")
    case.assertEqual(found["DONE_ARROW"], "0", "done has no ▼")
    case.assertEqual(found["YESBOX"], "14|7|4|3")
    case.assertEqual(found["YES"], "16,8")
    case.assertEqual(found["NO"], "16,10")
    case.assertEqual(found["CURSOR"], "▶,15,8")
    case.assertEqual(found["YES_CLEAR"], "0")
    case.assertEqual(found["LIST"], "4|7|14|4")
    case.assertEqual(found["LIST_NAME"], "BIDE")
    case.assertEqual(found["LIST_CURSOR"], "▶")
    case.assertEqual(found["LIST_PP"], "0")
    case.assertEqual(found["LIST_CLEAR"], "0")
    case.assertEqual(found["MSG_ARROW"], "1", "cont on the did-not-learn page")
    case.assertEqual(found["MSG_CLEAR"], "0")


def patched_tree():
    directory = tempfile.mkdtemp(prefix="lane-e-learn-boxes-")
    dest = Path(directory)
    archive = dest / "head.tar"
    subprocess.run(["git", "archive", "HEAD", "-o", str(archive)], cwd=ROOT, check=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(dest, filter="data")
    check = subprocess.run(
        ["git", "apply", "--check", str(NOTE)], cwd=dest, capture_output=True, text=True, check=False)
    if check.returncode != 0:
        # The note is already the landed screen. Reverse-check proves the
        # hunks are still exactly those lines, then the live files are the tree.
        reverse = subprocess.run(
            ["git", "apply", "--reverse", "--check", str(NOTE)],
            cwd=ROOT, capture_output=True, text=True, check=False)
        if reverse.returncode != 0:
            raise AssertionError(check.stderr or reverse.stderr or check.stdout)
        return DIALOG, SOURCE
    applied = subprocess.run(
        ["git", "apply", str(NOTE)], cwd=dest, capture_output=True, text=True, check=False)
    if applied.returncode != 0:
        raise AssertionError(applied.stderr or applied.stdout)
    return dest / "Source/ui/dialog.lua", dest / "Source/game/learningState.lua"


class LearnForgetBoxTests(unittest.TestCase):
    def test_pokered_box_yes_no_list_and_saved_screen(self):
        asm = (POKERED / "engine/pokemon/learn_move.asm").read_text(encoding="utf-8")
        self.assertIn("call SaveScreenTilesToBuffer1", asm.split("DontAbandonLearning:", 1)[0])
        trying = asm.split("TryingToLearn:", 1)[1]
        self.assertIn("hlcoord 14, 7", trying)
        self.assertIn("hlcoord 4, 7", trying)
        self.assertIn("ld b, 4", trying)
        self.assertIn("ld c, 14", trying)
        self.assertIn("ld a, 5", trying)
        boxes = (POKERED / "data/text_boxes.asm").read_text(encoding="utf-8")
        self.assertIn("db MESSAGE_BOX,       0, 12, 19, 17", boxes)
        naming = (ROOT / "Source/game/namingState.lua").read_text(encoding="utf-8")
        self.assertIn("TitleIdle.textBox(14, 7, 4, 3)", naming)
        self.assertIn("cursorCol = 15", naming)
        self.assertIn("yesRow = 8", naming)
        self.assertIn("noRow = 10", naming)
        self.assertIn('TitleIdle.CURSOR = "▶"', (ROOT / "Source/game/titleIdle.lua").read_text(encoding="utf-8"))
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertNotIn("--3way", note)

    def test_live_learn_box_keeps_the_pokered_screen(self):
        assert_pokered_screen(self, fields(run_probe(DIALOG, SOURCE)))

    def test_note_applies_cleanly_and_keeps_the_screen(self):
        dialog, learning = patched_tree()
        assert_pokered_screen(self, fields(run_probe(dialog, learning)))


if __name__ == "__main__":
    unittest.main()
