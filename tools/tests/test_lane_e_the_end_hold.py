#!/usr/bin/env python3
"""THE END returns to the title when the fade finishes.

pret/pokered af519899 scripts/HallOfFame.asm HallOfFameResetEventsAndSaveScript
calls HallOfFamePC, which ends at FadeInCredits of THE END, then:

    ld b, 5
    .delayLoop
        ld c, 600 / 5
        call DelayFrames

That is 600 DelayFrames. docs/validation/lane-g-hall-of-fame.md and
tools/tests/lane_g_hall_of_fame.py convert a DelayFrames count at 60Hz to
Playdate ticks at 30Hz with gb_frames * 30 // 60. The hold is 300 ticks.

The fade-completing advance starts the hold. THE END stays up for 300
advances, then the next advance sets return_to title. EventState changes
to the title only after that. MallocPoolSize stays 16645684. No skip.
"""
from tools.tests import _env as host_env

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAYER = ROOT / "Source/game/creditsPlayer.lua"
EVENTS = ROOT / "Source/game/eventState.lua"
NOTE = ROOT / "tools/notes/lane-e-the-end-hold.patch"
ASM = host_env.pokered_reference() / "scripts/HallOfFame.asm"
GB_FRAMES = 600
HOLD = GB_FRAMES * 30 // 60

PROBE = r"""
dofile(__SOURCE__)
local timing = {
    fade_hold = 5, fade_steps = 4,
    hold = {
        CRED_TEXT = 140, CRED_TEXT_FADE = 120, CRED_TEXT_FADE_MON = 90,
        CRED_TEXT_MON = 110, CRED_THE_END = 16,
    },
    preamble_frames = {100, 128},
    scroll_tiles = {7, 20},
}
local frames = {
    {command = "CRED_TEXT_FADE_MON", mon = "venusaur", lines = {"#MON", "BLUE VERSION STAFF"}},
    {command = "CRED_THE_END", ["end"] = true, lines = {}},
}
local state = CreditsPlayer.start(frames, timing)
local post = 0
local steps = 0
while not state.done do
    CreditsPlayer.advance(state)
    steps = steps + 1
    if steps > 5000 then break end
    if state.ending and not state.done and state.phase == "hold" and state.after_hold == "title" then
        post = post + 1
    end
end
io.write(string.format("POST|%d|%s|%s|%s\n", post, tostring(state.done), tostring(state.return_to), tostring(state.phase)))
"""


def post_fade(path):
    code = PROBE.replace("__SOURCE__", json.dumps(str(path)))
    result = subprocess.run(["lua5.4", "-e", code], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    line = [item for item in result.stdout.splitlines() if item.startswith("POST|")]
    if len(line) != 1:
        raise AssertionError(result.stdout)
    post, done, title, phase = line[0].split("|")[1:]
    return int(post), done, title, phase


class TheEndHoldTests(unittest.TestCase):
    def test_the_end_stays_up_for_the_pokered_hold_before_the_title(self):
        asm = ASM.read_text(encoding="utf-8")
        self.assertIn("ld b, 5", asm)
        self.assertIn("ld c, 600 / 5", asm)
        self.assertIn("jp Init", asm)
        self.assertEqual(HOLD, 300)
        events = EVENTS.read_text(encoding="utf-8")
        credits = events[events.index('self.phase=="credits"'):events.index("function EventState:handleButton")]
        self.assertIn("CreditsPlayer.advance(self.credits)", credits)
        self.assertIn('self.credits.return_to == "title"', credits)
        self.assertIn('self.machine:change("title")', events)
        post, done, title, phase = post_fade(PLAYER)
        self.assertEqual(done, "true")
        self.assertEqual(title, "title")
        self.assertEqual(phase, "done")
        self.assertEqual(
            post, HOLD,
            "THE END stays up for %s ticks after the fade; pokered holds %s "
            "DelayFrames, which is %s Playdate ticks, before Init"
            % (post, GB_FRAMES, HOLD),
        )

    def test_note_holds_the_end_for_300_ticks_then_returns(self):
        note = NOTE.read_text(encoding="utf-8")
        live = PLAYER.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertIn("local THE_END_HOLD <const> = 300", note)
        self.assertIn("local THE_END_HOLD <const> = 300", live)
        self.assertIn('state.after_hold = "title"', live)
        post, done, title, phase = post_fade(PLAYER)
        self.assertEqual((post, done, title, phase), (HOLD, "true", "title", "done"))


if __name__ == "__main__":
    unittest.main()
