#!/usr/bin/env python3
"""A move row with no score file must not abort the battle.

KantoMoveSfx maps bite to move_bite. Source/audio/score has no move_bite
file, and KantoSynth.sfx used to assert "unknown Kanto SFX" the moment the
player's Pokémon fainted. The cue returns false, and the faint cry plays
without asking scoreTicks for the missing score.
"""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class MoveSfxCrashTests(unittest.TestCase):
    def test_unknown_move_cue_does_not_assert(self):
        probe = r"""
local runs = {}
playdate = {
    sound = {
        getCurrentTime = function() return 0 end,
        kWaveSquare = "square",
        channel = { new = function()
            return { setVolume = function() end, addSource = function() end }
        end },
        synth = { new = function() return {} end },
    },
    file = { run = function(path) runs[#runs + 1] = path end },
}
dofile("Source/audio/engine.lua")
local ok, result = pcall(KantoSynth.sfx, "no-such-cue")
assert(ok, result)
assert(result == false, tostring(result))
local moveOk, moveResult = pcall(KantoSynth.sfx, "move_bite")
assert(moveOk, moveResult)
io.write(tostring(result))
"""
        completed = subprocess.run(
            ["lua5.4", "-e", probe], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertEqual(completed.stdout, "false")


if __name__ == "__main__":
    unittest.main()
