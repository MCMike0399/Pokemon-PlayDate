#!/usr/bin/env python3
"""The Name Rater YES path must accept a new nickname.

pret/pokered af519899 has no engine/events/name_rater.asm. The script is
scripts/NameRatersHouse.asm.

- Lines 4-9, NameRatersHouseYesNoScript: PrintText, YesNoChoice, then
  wCurrentMenuItem. Menu item 0 is YES, so Z is set and `jr nz` falls through.
- Lines 68-75: GiveItANiceNameText ("How about it?", text/NameRatersHouse.asm
  line 26), YesNoScript, and on YES (Z) PrintText of WhatShouldWeNameItText,
  farcall DisplayNameRaterScreen, and on a submitted name PokemonHasBeenRenamedText.
- engine/menus/naming_screen.asm DisplayNameRaterScreen lines 56-82: an empty
  wStringBuffer ('@') sets carry and the script takes ComeAnyTimeYouLikeText.
  Any other buffer is copied into wPartyMonNicks and carry is cleared.

NameRater.present asks "How about it?" and opens the keyboard without
NameRater.answer(state, true). The phase stays "decent". NameRater.rename
returns that phase unless it is "what", so a submitted nickname takes
NameRater.COME ("Fine! Come any time you like!"). This test drives that YES
path. It is red on that tree. It does not skip.
"""

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POKERED = Path(os.environ.get("POKERED_REFERENCE_DIR") or os.environ.get("POKERED") or "/tmp/pokemon-host/pokered")
SCRIPT = POKERED / "scripts/NameRatersHouse.asm"
TEXT = POKERED / "text/NameRatersHouse.asm"
NAMING = POKERED / "engine/menus/naming_screen.asm"
ABSENT = POKERED / "engine/events/name_rater.asm"
REVISION = "af519899719f0754965776faac0e836a3b906e6d"

FALLTHROUGH = [
    "ld hl, .GiveItANiceNameText",
    "call NameRatersHouseYesNoScript",
    "jr nz, .did_not_rename",
    "ld hl, .WhatShouldWeNameItText",
    "call PrintText",
    "farcall DisplayNameRaterScreen",
    "jr c, .did_not_rename",
    "ld hl, .PokemonHasBeenRenamedText",
]

PROBE = r"""
function import() end
SourceEventHandlers = {}
Story = {}
function Story.playerName() return "RED" end
function Story.dialogLines(pages)
    local lines = {}
    for index, page in ipairs(pages) do
        lines[index] = type(page) == "table" and page.text or page
    end
    return lines
end
function Story.storeNickname(mon, name)
    if not mon or type(name) ~= "string" or utf8.len(name) == nil then return false end
    local count = 0
    for _, code in utf8.codes(name) do
        if not ((code >= 32 and code <= 126) or code == 0x00D7 or code == 0x2642 or code == 0x2640) then
            return false
        end
        count = count + 1
    end
    if count < 1 or count > 10 then return false end
    mon.name = name
    return true
end
dofile("Source/game/namingState.lua")
local original = NameRater.answer
NameRater.answer = function(state, yes)
    local before = state.phase
    local after = original(state, yes)
    io.write(string.format("ANSWER|%s|%s|%s\n", before, tostring(yes), after))
    return after
end
local mon = {name = "SQUIRTLE"}
local last = ""
local game = {
    session = {
        party = function()
            return {members = function() return {mon} end}
        end,
    },
    machine = {},
}
function game.machine:push(kind, payload, onComplete)
    if kind == "dialog" then
        last = table.concat(payload, "\n")
        io.write("DIALOG|" .. last:gsub("\n", "/") .. "\n")
        if onComplete then onComplete() end
    elseif kind == "naming" and payload.kind == "yesno" then
        io.write("YESNO|" .. payload.prompt .. "\n")
        payload.onDone(true)
    elseif kind == "naming" and payload.kind == "mon" then
        io.write("KEYBOARD|" .. tostring(payload.speciesName) .. "\n")
        payload.onDone("ACE")
    else
        io.write("UNEXPECTED|" .. tostring(kind) .. "\n")
    end
end
local opened = NameRater.present(game)
io.write("OPENED|" .. tostring(opened) .. "\n")
io.write("MON|" .. tostring(mon.name) .. "\n")
io.write("LAST|" .. last:gsub("\n", "/") .. "\n")
"""


def lua_bin():
    chosen = os.environ.get("LUA")
    if chosen:
        return chosen
    for candidate in ("/tmp/lua54/bin/lua5.4", "/tmp/lua54/bin/lua", "/tmp/lua-5.4.7/src/lua"):
        if os.path.isfile(candidate):
            return candidate
    raise RuntimeError("lua 5.4 is not installed")


def require_reference():
    missing = [str(path) for path in (SCRIPT, TEXT, NAMING) if not path.is_file()]
    if missing:
        raise RuntimeError("pokered af519899 Name Rater sources missing: " + ", ".join(missing))
    if ABSENT.is_file():
        raise RuntimeError("engine/events/name_rater.asm is present; af519899 cites scripts/NameRatersHouse.asm")
    revision = subprocess.run(
        ["git", "-C", str(POKERED), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if revision != REVISION:
        raise RuntimeError("pokered revision " + revision + " is not " + REVISION)


def fallthrough_lines():
    require_reference()
    body = SCRIPT.read_text(encoding="utf-8").splitlines()
    found = [line.strip() for line in body[67:75]]
    if found != FALLTHROUGH:
        raise AssertionError("NameRatersHouse.asm:68-75 changed:\n" + "\n".join(found))
    text = TEXT.read_text(encoding="utf-8")
    if 'para "How about it?"' not in text:
        raise AssertionError('text/NameRatersHouse.asm has no "How about it?"')
    screen = NAMING.read_text(encoding="utf-8").splitlines()
    window = "\n".join(line.strip() for line in screen[55:82])
    if "DisplayNameRaterScreen::" not in window or "cp '@'" not in window or "wPartyMonNicks" not in window:
        raise AssertionError("DisplayNameRaterScreen lines 56-82 no longer copy a submitted nickname")
    return found


class NameRaterRenameTests(unittest.TestCase):
    def test_how_about_it_yes_accepts_the_nickname(self):
        fallthrough_lines()
        binary = lua_bin()
        result = subprocess.run(
            [binary, "-"],
            input=PROBE, text=True, capture_output=True, cwd=ROOT, check=False,
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr or result.stdout)
        output = result.stdout
        self.assertIn("ANSWER|decent|true|what", output, output)
        self.assertIn("KEYBOARD|SQUIRTLE", output, output)
        self.assertIn("MON|ACE", output, output)
        last = [line for line in output.splitlines() if line.startswith("LAST|")]
        self.assertEqual(len(last), 1, output)
        self.assertIn("has been renamed", last[0], output)
        self.assertIn("ACE!", last[0], output)
        self.assertNotIn("Come any", last[0], output)


if __name__ == "__main__":
    unittest.main()
