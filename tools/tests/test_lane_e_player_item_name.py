"""Battle item lines and the prize line use the player's name.

data/text/text_7.asm:1 _ItemUseText001
    text "<PLAYER> used@"
data/text/text_2.asm:868 _MoneyForWinningText
    text "<PLAYER> got ¥@"
    text_bcd wAmountMoneyWon, 3 | LEADING_ZEROES | LEFT_ALIGN
    line "for winning!"

A player named BLUE still gets "RED used FULL RESTORE" and
"RED used HYPER POTION on" from Battle:useItem. The prize page already
goes through <PLAYER>. The handoff is tools/notes/lane-e-player-item-name.patch.
"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATTLE = ROOT / "Source/battle/battle.lua"
EVENTS = ROOT / "Source/game/trainerEvents.lua"
DIALOGUE = ROOT / "Source/data/midgameSaffron/dialogue.json"


def slice_function(text, signature):
    start = text.index(signature)
    rest = text[start + len(signature):]
    end = rest.find("\nfunction ")
    if end < 0:
        end = len(rest)
    return text[start:start + len(signature) + end]


class PlayerItemNameTests(unittest.TestCase):
    def test_item_use_line_uses_the_player_name(self):
        body = slice_function(BATTLE.read_text(), "function Battle:useItem")
        # Both the X-item branch and the medicine branch hardcode RED.
        self.assertEqual(body.count('self:say("RED used "'), 0)
        self.assertEqual(body.count('playerName.." used "'), 2)

    def test_prize_line_uses_the_player_name(self):
        attach = slice_function(EVENTS.read_text(), "function TrainerEvents:attachBattle")
        self.assertIn('local playerName = title and title.playerName or "RED"', attach)
        self.assertIn("player = playerName", attach)
        self.assertIn('{"_MoneyForWinningText"}', attach)
        self.assertIn("battle.prizeLine = money[1].text", attach)
        win = BATTLE.read_text().split("if won then", 1)[1].split("if not playerTeamAlive", 1)[0]
        self.assertIn("self:say(self.prizeLine)", win)
        self.assertNotIn("RED got", win)
        recipe = json.loads(DIALOGUE.read_text())["texts"]["_MoneyForWinningText"]["recipe"]
        texts = [step.get("text") for step in recipe if step.get("op") in ("text", "line")]
        self.assertEqual(texts, ["<PLAYER> got ¥@", "for winning!"])
