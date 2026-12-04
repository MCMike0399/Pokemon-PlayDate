#!/usr/bin/env python3
"""B on the shift party must send the foe.

pret/pokered af519899 engine/battle/core.asm HandleEnemyMonFainted shows
YES/NO, and YES opens the party. Carry from that party jumps to .next7.
The foe is sent. The lead stays out.

BattleScene:completeSelection currently clears the party and calls
updateShiftMenu, so YES/NO is shown again. The next A opens the same party.
tools/notes/lane-e-route8-forced-switch.patch calls declineShift first.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENE = ROOT / "Source/battle/battleScene.lua"


def cancel_branch(text):
    body = text.split("function BattleScene:completeSelection(cancelled)", 1)[1]
    body = body.split("\nfunction ", 1)[0]
    return body.split("if cancelled and self.battle.shiftChoice then", 1)[1]


class Route8ShiftPartyCancelTests(unittest.TestCase):
    def test_cancel_sends_the_foe_before_the_question_can_reopen(self):
        branch = cancel_branch(SCENE.read_text(encoding="utf-8"))
        decline = branch.find("declineShift()")
        reopen = branch.find("updateShiftMenu()")
        self.assertGreaterEqual(decline, 0)
        self.assertGreaterEqual(reopen, 0)
        self.assertLess(decline, reopen)


if __name__ == "__main__":
    unittest.main()
