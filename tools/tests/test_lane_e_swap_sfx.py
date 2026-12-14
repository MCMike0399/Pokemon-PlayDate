#!/usr/bin/env python3
"""SFX_SWAP is pokered SFX_Swap_1, and playSFX actually starts it.

learn_move.asm plays SFX_SWAP between "1, 2 and..." and " Poof!".
The score is generated from audio/sfx/swap_1.asm. A cue with no score
makes KantoSynth.sfx return false.
"""
from tools.tests import _env as host_env

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POKERED = host_env.pokered_reference()

PROBE = r"""
local root = arg[1]
local played = {}
playdate = {
  file = {
    run = function(path)
      if path == "audio/score/swap" then
        dofile(root .. "/Source/audio/score/swap.lua")
      end
    end,
  },
  sound = {
    kWaveSquare = 1,
    getCurrentTime = function() return 0 end,
    channel = { new = function()
      return { setVolume = function() end, addSource = function() end }
    end },
    synth = { new = function()
      return {
        noteOff = function() end,
        setParameter = function() end,
        setADSR = function() end,
        playNote = function(_, pitch, amplitude, seconds)
          played[#played + 1] = {pitch, amplitude, seconds}
          return true
        end,
      }
    end },
  },
}
function import(path)
  dofile(root .. "/Source/" .. path .. ".lua")
end
KantoWaveforms = {}
dofile(root .. "/Source/audio/events.lua")
dofile(root .. "/Source/audio/engine.lua")
local cue = KantoEvents.cues.SFX_SWAP
if not cue then
  io.write("PLAY|false\nNOTES|0\n")
  os.exit(0)
end
local ok = KantoSynth.sfx(cue.score)
io.write("PLAY|" .. tostring(ok) .. "\n")
io.write("SCORE|" .. tostring(cue.score) .. "\n")
io.write("NOTES|" .. #played .. "\n")
if played[1] then
  io.write(string.format("NOTE|%.4f|%.4f|%.4f\n", played[1][1], played[1][2], played[1][3]))
end
"""


class SwapSfxTests(unittest.TestCase):
    def test_swap_score_comes_from_pokered_and_plays(self):
        header = (POKERED / "audio/headers/sfxheaders1.asm").read_text(encoding="utf-8")
        block = header.split("SFX_Swap_1::", 1)[1].split("SFX_59_1::", 1)[0]
        self.assertIn("channel 5, SFX_Swap_1_Ch5", block)
        self.assertIn("channel 6, SFX_Swap_1_Ch6", block)
        body = (POKERED / "audio/sfx/swap_1.asm").read_text(encoding="utf-8")
        self.assertIn("square_note 8, 14, 1, 1856", body)
        self.assertIn("square_note 8, 11, 1, 1857", body)
        from tools.audio.scores import generate
        payloads = generate(str(POKERED))
        score = payloads["Source/audio/score/swap.lua"]
        self.assertEqual((ROOT / "Source/audio/score/swap.lua").read_bytes(), score)
        self.assertIn(b"audio1:SFX_Swap_1", score)
        self.assertIn(b"KantoScores.swap", score)
        from tools.audio.events import build, emit
        data = build(str(POKERED))
        cue = data["cues"]["SFX_SWAP"]
        self.assertEqual(cue["score"], "swap")
        self.assertEqual(cue["kind"], "sfx")
        self.assertEqual(cue["token"], "SFX_SWAP")
        self.assertIn("engine/pokemon/learn_move.asm", cue["source"])
        self.assertEqual((ROOT / "Source/audio/events.lua").read_bytes(), emit(data))
        engine = (ROOT / "Source/audio/engine.lua").read_text(encoding="utf-8")
        self.assertIn("\n    swap = 2,", engine)
        probe = host_env.scratch_file("lane_e_swap_sfx_probe.lua")
        probe.write_text(PROBE)
        completed = subprocess.run(
            ["lua5.4", str(probe), str(ROOT)],
            cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        rows = {}
        for line in completed.stdout.splitlines():
            key, _, value = line.partition("|")
            rows[key] = value
        self.assertEqual(rows["PLAY"], "true")
        self.assertEqual(rows["SCORE"], "swap")
        self.assertGreater(int(rows["NOTES"]), 0)
        self.assertIn("NOTE", rows)


if __name__ == "__main__":
    unittest.main()
