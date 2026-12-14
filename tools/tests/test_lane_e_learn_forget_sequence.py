#!/usr/bin/env python3
"""The forget list still asks for a confirm and waits for A on Poof.

pret/pokered af519899 engine/pokemon/learn_move.asm writes the move when
the list returns. OneTwoAndText prints "1, 2 and..." and text_pause.
text_pause (home/text.asm TextCommand_PAUSE) waits DelayFrames 30 unless
A or B is already held, then continues with no new press. The text_asm
plays SFX_SWAP and PoofText adds " Poof!" on that same line, then another
text_pause. ForgotAndText then shows the forgotten move and "And...".
There is no "Forget X and learn Y?" page.

DelayFrames is a 60Hz vblank. A Playdate tick is two of those, so the
wait is 30 * 30 // 60 = 15 ticks.

This fails on live Source. tools/notes/lane-e-learn-forget-sequence.patch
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
NOTE = ROOT / "tools/notes/lane-e-learn-forget-sequence.patch"
POKERED = host_env.pokered_reference()
PAUSE_FRAMES = 30 * 30 // 60

PROBE = r"""
justPressed = false
held = false
sounds = {}
playdate = {
  graphics = {
    kColorWhite = 1, kColorBlack = 0,
    getFont = function() return {} end,
    getSystemFont = function() return { getHeight = function() return 16 end, getLeading = function() return 0 end } end,
    setFont = function() end, setColor = function() end,
    setDrawOffset = function() end, getDrawOffset = function() return 0, 0 end,
    fillRect = function() end, drawRect = function() end, clear = function() end,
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
  self.onSelect = onSelect
  self.onCancel = onCancel
  self.isActive = true
  self.selectedIndex = 1
end
function BattleMenu:hide() self.isActive = false end
function BattleMenu:draw() end
function BattleMenu:handleInput() end
KantoAudio = { playSFX = function(name) sounds[#sounds + 1] = name end }
SourceText = { nextBoundary = function(line, index) return index + 1 end }
moveData = {
  bubble = {name = "BUBBLE", maxPP = 30},
  bide = {name = "BIDE", maxPP = 10},
  tackle = {name = "TACKLE", maxPP = 35},
  tailWhip = {name = "TAIL WHIP", maxPP = 30},
  withdraw = {name = "WITHDRAW", maxPP = 40},
}
Teaching = { protectedMove = function() return false end }
dofile(arg[1])
dofile(arg[2])
local mon = {
  name = "SQUIRTLE", species = "squirtle",
  moves = {"bide", "tackle", "tailWhip", "withdraw"},
  pp = {bide = 10, tackle = 35, tailWhip = 30, withdraw = 40},
}
function mon:is() return true end
function mon:getPendingMoveChoices() return {{id = 1, move = "bubble"}} end
function mon:hasMove() return false end
function mon:resolveMoveChoice(_, _, slot)
  return {kind = "learned", forgotten = self.moves[slot], move = "bubble"}
end
local learning = LearningState({})
learning.active = true
learning.visit = 1
learning.pokemon = mon
learning.pendingMove = "bubble"
learning.results = {}
learning:showReplacement()
learning.menu.onSelect(1)
local confirm = LearningState.showConfirmation and "present" or "absent"
io.write("PHASE|" .. tostring(learning.phase) .. "\n")
io.write("CONFIRM|" .. confirm .. "\n")
io.write("PAUSE|" .. tostring(Dialog.TEXT_PAUSE_FRAMES or 0) .. "\n")
local dialog = learning.dialog
if learning.phase ~= "message" or not dialog.isActive or not dialog.lines[1] then
  io.write("STEPS|0\nLINE|\nSTEPS2|0\nLINE2|\nSOUND|none\nAND|false\n")
  os.exit(0)
end
local function printed()
  local parts = {}
  for _, line in ipairs(dialog.lines) do parts[#parts + 1] = line end
  return table.concat(parts, "||")
end
local function pump()
  local start = dialog.currentLine
  dialog.charIndex = #dialog.lines[start]
  local steps = 0
  for i = 1, 40 do
    learning:handleInput()
    steps = i
    if dialog.currentLine ~= start then break end
  end
  return steps
end
local steps = pump()
io.write("STEPS|" .. steps .. "\n")
io.write("LINE|" .. (dialog.lines[dialog.currentLine] or "") .. "\n")
local steps2 = pump()
io.write("STEPS2|" .. steps2 .. "\n")
io.write("LINE2|" .. (dialog.lines[dialog.currentLine] or "") .. "\n")
io.write("SOUND|" .. table.concat(sounds, ",") .. "\n")
io.write("AND|" .. (printed():find("And...", 1, true) and "true" or "false") .. "\n")
io.write("PAGES|" .. printed() .. "\n")
"""


def run_probe(dialog_path, learning_path):
    probe = host_env.scratch_file("lane_e_learn_sequence_probe.lua")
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


def assert_poof(case, found):
    case.assertEqual(found["CONFIRM"], "absent")
    case.assertNotEqual(found["PHASE"], "confirm")
    case.assertEqual(found["PAUSE"], str(PAUSE_FRAMES))
    case.assertEqual(found["STEPS"], str(PAUSE_FRAMES))
    case.assertEqual(found["LINE"], "1, 2 and... Poof!")
    case.assertEqual(found["SOUND"], "SFX_SWAP")
    case.assertEqual(found["STEPS2"], str(PAUSE_FRAMES))
    case.assertIn("forgot", found["LINE2"])
    case.assertEqual(found["AND"], "true")
    case.assertNotIn("Forget", found.get("PAGES", ""))


def patched_tree():
    directory = tempfile.mkdtemp(prefix="lane-e-learn-sequence-")
    dest = Path(directory)
    archive = dest / "head.tar"
    subprocess.run(["git", "archive", "HEAD", "-o", str(archive)], cwd=ROOT, check=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(dest, filter="data")
    check = subprocess.run(
        ["git", "apply", "--check", str(NOTE)], cwd=dest, capture_output=True, text=True, check=False)
    if check.returncode != 0:
        # The note is already the landed sequence. Reverse-check proves the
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


class LearnForgetSequenceTests(unittest.TestCase):
    def test_pokered_pauses_then_plays_swap_before_poof(self):
        text = (POKERED / "home/text.asm").read_text(encoding="utf-8")
        pause = text.split("TextCommand_PAUSE::", 1)[1].split("TextCommand_SOUND::", 1)[0]
        self.assertIn("ld c, 30", pause)
        self.assertIn("call DelayFrames", pause)
        asm = (POKERED / "engine/pokemon/learn_move.asm").read_text(encoding="utf-8")
        block = asm.split("OneTwoAndText:", 1)[1].split("HMCantDeleteText:", 1)[0]
        self.assertIn("text_pause", block)
        self.assertIn("SFX_SWAP", block)
        self.assertIn("PoofText", block)
        self.assertEqual(PAUSE_FRAMES, 15)
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertNotIn("--3way", note)
        self.assertIn("SFX_SWAP", note)

    def test_live_poof_auto_advances_without_input(self):
        assert_poof(self, fields(run_probe(DIALOG, SOURCE)))

    def test_note_applies_cleanly_and_auto_advances_poof(self):
        dialog, learning = patched_tree()
        assert_poof(self, fields(run_probe(dialog, learning)))


if __name__ == "__main__":
    unittest.main()
