#!/usr/bin/env python3
"""In-battle item text still appends 'on <MON>!'.

pret/pokered af519899 data/text/text_7.asm:

    _ItemUseText001::
        text "<PLAYER> used@"
    _ItemUseText002::
        text_ram wStringBuffer
        text "!"

engine/items/item_effects.asm ItemUseText00 prints those two text_fars
with text_low, so the item name continues the same sentence. The battle
box is "<PLAYER> used POTION!" and not a second row "on MEWTWO!".

A follow-up is a different pokered text, never an invented "HP restored":
    text_2.asm _PotionText          <NICK> / recovered by <N>!
    text_2.asm _ReviveText          <NICK> / is revitalized!
    text_2.asm _AntidoteText        <NICK> was / cured of poison!
    text_2.asm _BurnHealText        <NICK>'s / burn was healed!
    text_2.asm _IceHealText         <NICK> was / defrosted!
    text_2.asm _AwakeningText       <NICK> / woke up!
    text_2.asm _ParlyzHealText      <NICK>'s / rid of paralysis!
    text_2.asm _FullHealText        <NICK>'s / health returned!
    text_6.asm _PPRestoredText      PP was restored.
    text_6.asm _ItemUseNoEffectText It won't have any / effect.
Those are party-menu messages (party_menu.asm RedrawPartyMenu), not a
second battle row. The X-item follow-up is a battle text:
text_3.asm _MonsStatsRoseText is "<USER>'s" and _RoseText is " rose!"
after the stat name (ItemUseXStat calls StatModifierUpEffect).

Battle:useItem says "<PLAYER> used <ITEM> on <MON>!" for both the X-item
branch and the medicine branch. This test fails until
tools/notes/lane-e-battle-item-use-text.patch is applied. MallocPoolSize
stays 16645684. No skip.
"""
from tools.tests import _env as host_env

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATTLE = ROOT / "Source/battle/battle.lua"
NOTE = ROOT / "tools/notes/lane-e-battle-item-use-text.patch"
POKERED = host_env.pokered_reference()
USE = 'self:say(playerName.." used "..item.name.."!")'
ON = 'self:say(playerName.." used "..item.name.." on "..target.name.."!")'
ROSE = 'self:say(target.name.."\'s\\n"..labels[stat].." rose!")'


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
    """Dialog.paginate for one sentence: explicit newline, then 18 tiles."""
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


def use_body():
    text = BATTLE.read_text(encoding="utf-8")
    start = text.index("function Battle:useItem")
    return text[start:].split("\nfunction ", 1)[0]


def spoken(player, item, mon):
    body = use_body()
    if body.count(USE) == 2 and ON not in body:
        return "%s used %s!" % (player, item)
    if body.count(ON) == 2:
        return "%s used %s on %s!" % (player, item, mon)
    raise AssertionError("useItem does not have two copies of one item sentence")


class BattleItemUseTextTests(unittest.TestCase):
    def test_potion_is_player_used_item_with_no_on_mon_row(self):
        asm = (POKERED / "data/text/text_7.asm").read_text(encoding="utf-8")
        first = asm.split("_ItemUseText001::", 1)[1].split("_GotOnBicycleText1::", 1)[0]
        self.assertIn('text "<PLAYER> used@"', first)
        self.assertIn("text_ram wStringBuffer", first)
        self.assertIn('text "!"', first)
        effects = (POKERED / "engine/items/item_effects.asm").read_text(encoding="utf-8")
        block = effects.split("ItemUseText00:", 1)[1].split("GotOnBicycleText:", 1)[0]
        self.assertIn("text_far _ItemUseText001", block)
        self.assertIn("text_low", block)
        self.assertIn("text_far _ItemUseText002", block)
        draw = (ROOT / "Source/ui/dialog.lua").read_text(encoding="utf-8")
        self.assertIn("GbFont.drawString(clip(row1), 1, 14)", draw)
        self.assertIn("GbFont.drawString(clip(row2), 1, 16)", draw)

        pages = paginate(spoken("ASH", "POTION", "MEWTWO"))
        self.assertEqual(
            pages,
            ["ASH used POTION!"],
            "_ItemUseText001/002 is '<PLAYER> used' then the item and '!'. "
            "ASH used POTION on MEWTWO! draws 'on MEWTWO!' on row 16.",
        )
        self.assertNotIn("on MEWTWO", pages[0])

    def test_a_long_item_wraps_the_item_name_not_an_on_mon_row(self):
        pages = paginate(spoken("ASH", "FULL RESTORE", "MEWTWO"))
        self.assertEqual(pages, ["ASH used FULL\nRESTORE!"])
        self.assertNotIn("on ", "\n".join(pages))
        # 19 tiles, so the item name itself wraps. The second row is
        # still the item, not "on <MON>!".
        x_pages = paginate(spoken("BLUE", "X ATTACK", "SLOWPOKE"))
        self.assertEqual(x_pages, ["BLUE used X\nATTACK!"])
        self.assertNotIn("on SLOWPOKE", "\n".join(x_pages))

    def test_x_item_follow_up_is_the_rose_text_and_medicine_adds_no_invented_row(self):
        body = use_body()
        x_branch = body.split("item.effect == \"statStage\"", 1)[1].split(
            "local legal=", 1)[0]
        self.assertIn(ROSE, x_branch)
        rose = (POKERED / "data/text/text_3.asm").read_text(encoding="utf-8")
        stats = rose.split("_MonsStatsRoseText::", 1)[1].split("_GreatlyRoseText::", 1)[0]
        rose_text = rose.split("_RoseText::", 1)[1].split("_MonsStatsFellText::", 1)[0]
        self.assertIn('text "<USER>\'s"', stats)
        self.assertIn('text " rose!"', rose_text)
        medicine = body.split("local legal=", 1)[1]
        script = medicine.split("self:runScript(function()", 1)[1].split("end)", 1)[0]
        says = [line.strip() for line in script.splitlines() if "self:say" in line]
        self.assertEqual(says, [USE])
        self.assertNotIn("HP restored", script)
        self.assertNotIn("recovered by", script)

    def test_note_cites_the_pokered_follow_ups_and_does_not_touch_the_pool(self):
        note = NOTE.read_text(encoding="utf-8")
        self.assertNotIn("MallocPoolSize", note)
        self.assertIn(USE, note)
        self.assertIn(ROSE, note)
        text = (POKERED / "data/text/text_2.asm").read_text(encoding="utf-8")
        potion = text.split("_PotionText::", 1)[1].split("_AntidoteText::", 1)[0]
        revive = text.split("_ReviveText::", 1)[1].split("_RareCandyText::", 1)[0]
        antidote = text.split("_AntidoteText::", 1)[1].split("_ParlyzHealText::", 1)[0]
        full = text.split("_FullHealText::", 1)[1].split("_ReviveText::", 1)[0]
        self.assertIn('line "recovered by @"', potion)
        self.assertIn('line "is revitalized!"', revive)
        self.assertIn('line "cured of poison!"', antidote)
        self.assertIn('line "health returned!"', full)
        six = (POKERED / "data/text/text_6.asm").read_text(encoding="utf-8")
        pp = six.split("_PPRestoredText::", 1)[1].split("_BootedUpTMText::", 1)[0]
        none = six.split("_ItemUseNoEffectText::", 1)[1].split("_ThrowBallAtTrainerMonText1::", 1)[0]
        self.assertIn('text "PP was restored."', pp)
        self.assertIn('text "It won\'t have any"', none)
        self.assertIn('line "effect."', none)
        for label in (
            "_PotionText", "_ReviveText", "_AntidoteText", "_BurnHealText",
            "_IceHealText", "_AwakeningText", "_ParlyzHealText", "_FullHealText",
            "_PPRestoredText", "_ItemUseNoEffectText", "_MonsStatsRoseText", "_RoseText",
        ):
            self.assertIn(label, note)


if __name__ == "__main__":
    unittest.main()
