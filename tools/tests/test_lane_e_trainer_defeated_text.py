#!/usr/bin/env python3
"""The trainer defeat line leaves row 16 empty.

pret/pokered af519899 data/text/text_2.asm _TrainerDefeatedText:

    text "<PLAYER> defeated"
    line "@"
    text_ram wTrainerName
    text "!"

Dialog draws the first row at bccoord 1, 14 and the second at hlcoord
1, 16. engine/battle/get_trainer_name.asm copies wRivalName into
wTrainerName for RIVAL1, RIVAL2 and RIVAL3. Every other class copies
TrainerNames (BUG CATCHER, BROCK, and the rest).

The port joins the sentence with a space. "ASH defeated GARY!" is 18
tiles, so the page is one row and row 16 is empty. "ASH defeated BUG
CATCHER!" wraps to "ASH defeated BUG" / "CATCHER!", which is not the
class name on row 16. SPRITE_BLUE already supplies Story.rivalName, and
an ordinary trainer keeps npc.name / definition.name. Both go through
the same say. This test fails until
tools/notes/lane-e-trainer-defeated-text.patch is applied. MallocPoolSize
stays 16645684. No skip.
"""
from tools.tests import _env as host_env

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATTLE = ROOT / "Source/battle/battle.lua"
FIELD = ROOT / "Source/game/fieldBattle.lua"
EVENTS = ROOT / "Source/game/trainerEvents.lua"
DIALOG = ROOT / "Source/ui/dialog.lua"
NOTE = ROOT / "tools/notes/lane-e-trainer-defeated-text.patch"
POKERED = host_env.pokered_reference()
BUG = ROOT / "Source/data/contentCache/chunks-v2/e0/e0ac85d5f87307f44363d1817a70d1dd3de0443fe93d03bf6beb464ad3137f7e.json"
NEWLINE = 'playerName .. " defeated\\n" .. self.trainerName .. "!"'
JOINED = 'playerName .. " defeated " .. self.trainerName .. "!"'


def wrap_line(text, width=18):
    chars = list(text)
    if len(chars) <= width:
        return [text]
    chunks = []
    index = 0
    while index < len(chars):
        last = min(index + width - 1, len(chars) - 1)
        if last == len(chars) - 1:
            chunks.append("".join(chars[index:]))
            break
        break_at = None
        for cursor in range(last, index - 1, -1):
            if chars[cursor] == " ":
                break_at = cursor
                break
        if break_at is not None and break_at > index:
            chunks.append("".join(chars[index:break_at]))
            index = break_at + 1
            while index < len(chars) and chars[index] == " ":
                index += 1
        else:
            chunks.append("".join(chars[index:last + 1]))
            index = last + 1
    return chunks or [""]


def paginate(text):
    pages = []
    rows = []

    def emit():
        nonlocal rows
        if rows:
            pages.append("\n".join(rows))
            rows = []

    def push(row):
        nonlocal rows
        if len(rows) == 2:
            emit()
        rows.append(row)

    for hard in text.split("\n"):
        for chunk in wrap_line(hard):
            push(chunk)
    emit()
    return pages or [""]


def rows(page):
    if "\n" not in page:
        return page, ""
    first, second = page.split("\n", 1)
    return first, second


def victory():
    text = BATTLE.read_text(encoding="utf-8")
    return text.split("function Battle:_resolveFaintCheckpoint", 1)[1].split("\nfunction ", 1)[0]


def spoken(player, trainer):
    body = victory()
    say = "self:say(" + NEWLINE + ")"
    message = "self.message = self.prizeLine or (" + NEWLINE + ")"
    if say in body and message in body:
        return "%s defeated\n%s!" % (player, trainer)
    if JOINED in body:
        return "%s defeated %s!" % (player, trainer)
    raise AssertionError("defeat say is neither the two-row text nor the joined sentence")


class TrainerDefeatedTextTests(unittest.TestCase):
    def test_rival_and_ordinary_trainer_put_the_name_on_row_16(self):
        asm = (POKERED / "data/text/text_2.asm").read_text(encoding="utf-8")
        defeated = asm.split("_TrainerDefeatedText::", 1)[1].split("_PlayerMonFaintedText::", 1)[0]
        self.assertIn('text "<PLAYER> defeated"', defeated)
        self.assertIn("text_ram wTrainerName", defeated)
        self.assertIn('text "!"', defeated)
        self.assertLess(defeated.index('text "<PLAYER> defeated"'), defeated.index("text_ram wTrainerName"))
        names = (POKERED / "engine/battle/get_trainer_name.asm").read_text(encoding="utf-8")
        self.assertIn("ld hl, wRivalName", names)
        self.assertIn("cp RIVAL1", names)
        self.assertIn("cp RIVAL2", names)
        self.assertIn("cp RIVAL3", names)
        self.assertIn("ld de, wTrainerName", names)
        listed = (POKERED / "data/trainers/names.asm").read_text(encoding="utf-8")
        self.assertIn('li "BUG CATCHER"', listed)
        draw = DIALOG.read_text(encoding="utf-8")
        self.assertIn("GbFont.drawString(clip(row1), 1, 14)", draw)
        self.assertIn("GbFont.drawString(clip(row2), 1, 16)", draw)

        construct = FIELD.read_text(encoding="utf-8")
        self.assertLess(
            construct.index("local trainerName = plan.npc and plan.npc.name"),
            construct.index('sprite == "SPRITE_BLUE"'),
        )
        self.assertIn("trainerName = Story.rivalName(plan.game)", construct)
        attach = EVENTS.read_text(encoding="utf-8")
        attach = attach.split("function TrainerEvents:attachBattle", 1)[1].split("\nfunction ", 1)[0]
        self.assertIn("local expectedName = value.definition.name", attach)
        self.assertIn('sprite_source == "SPRITE_BLUE"', attach)
        self.assertIn("expectedName = Story.rivalName(owners[self].game)", attach)
        ordinary = json.loads(BUG.read_text(encoding="utf-8"))
        self.assertEqual(ordinary["name"], "BUG CATCHER")
        self.assertNotEqual(ordinary["sprite_source"], "SPRITE_BLUE")

        # 18 tiles, so the joined sentence never reaches row 16.
        self.assertEqual(len("ASH defeated GARY!"), 18)
        rival = rows(paginate(spoken("ASH", "GARY"))[0])
        self.assertEqual(
            rival,
            ("ASH defeated", "GARY!"),
            "wRivalName belongs on row 16. The joined line fills row 14 "
            "and leaves row 16 empty.",
        )
        catcher = rows(paginate(spoken("ASH", "BUG CATCHER"))[0])
        self.assertEqual(
            catcher,
            ("ASH defeated", "BUG CATCHER!"),
            "an ordinary trainer's wTrainerName is the whole class name "
            "on row 16, not the tail of a wrapped sentence.",
        )

    def test_note_splits_the_rows_and_does_not_touch_the_pool(self):
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertIn("defeated\\n", note)
        self.assertIn("_TrainerDefeatedText", note)


if __name__ == "__main__":
    unittest.main()
