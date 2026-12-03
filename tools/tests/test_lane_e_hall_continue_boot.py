#!/usr/bin/env python3
"""A harness import must still boot the Hall of Fame continue.

pret/pokered af519899 data/maps/special_warps.asm .PalletTown is
fly_warp PALLET_TOWN, 5, 6. engine/menus/main_menu.asm special-warps a
Continue whose map is HALL_OF_FAME and whose wNumHoFTeams is not zero.

The harness imports postgameStory after Contracts exists. That path used
to register the static suite and skip boot(), so installContinue never
wrapped the title Continue and the save stayed in the Hall.
"""

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVISION = "af519899719f0754965776faac0e836a3b906e6d"
SPAWN = ("pokered:PALLET_TOWN", 5, 6, "down")
HALL = ("pokered:HALL_OF_FAME", 5, 2, "up")

HOST = r"""
local root = arg[1]
json = {
    decodeFile = function(path)
        if path:find("story.json", 1, true) then
            return {
                schema = 1,
                source_revision = "af519899719f0754965776faac0e836a3b906e6d",
                rematch = {
                    hall_zone = "pokered:HALL_OF_FAME",
                    oak_id = "oak",
                    champion_flag = "EVENT_BEAT_CHAMPION_RIVAL",
                    continue_spawn = {
                        zone_id = "pokered:PALLET_TOWN", x = 5, y = 6, facing = "down",
                    },
                    roster = { roster = "same" },
                },
                cave = { floors = {}, mewtwo = { id = "mew" }, hide = "HIDE" },
                power_plant = { items = {}, statics = {} },
                fossil = { scientist = { id = "sci" }, island_zone = "z", island_map = "m" },
                deviations = { mew = { npc = { id = "gift" } } },
            }
        end
        return { schema = 1, source_revision = "af519899719f0754965776faac0e836a3b906e6d", texts = {} }
    end,
}
GameSession = {
    _copy = function(value)
        if type(value) ~= "table" then return value end
        local out = {}
        for key, item in pairs(value) do out[key] = GameSession._copy(item) end
        return out
    end,
}
local place = { zone_id = "pokered:HALL_OF_FAME", x = 5, y = 2, facing = "up" }
GameContext = {}
function GameContext:installSession(candidate)
    local location = candidate:location()
    place = { zone_id = location.zone_id, x = location.x, y = location.y, facing = location.facing }
    return true
end
GameSaves = {}
function GameSaves:continueGame()
    return GameContext:installSession(self.candidate)
end
function GameSaves:continuePreparedTitle()
    return GameContext:installSession(self.candidate)
end
Contracts = { register = function() end }
HarnessBuild = { enabled = true }
PostgameStaticContracts = { run = function() return { ok = true, passed = 0, failed = 0, tests = {} } end }
local before = GameSaves.continuePreparedTitle
local source = assert(io.open(root .. "/Source/game/postgameStory.lua")):read("a")
assert(load(source, "@postgameStory.lua"))()
local loc = { zone_id = "pokered:HALL_OF_FAME", x = 5, y = 2, facing = "up" }
local candidate = {
    location = function()
        return { zone_id = loc.zone_id, x = loc.x, y = loc.y, facing = loc.facing }
    end,
    hallOfFame = function()
        return { teams = { { species = "charizard" } } }
    end,
    worldData = function() return {} end,
    flags = function() return {} end,
    checkpoint = function()
        return { zone_id = "pokered:PALLET_TOWN", x = 3, y = 17, facing = "up" }
    end,
    captureTraversal = function(_, snapshot)
        loc = snapshot.location
        return true
    end,
}
SourceActors = { describe = function() return { ok = true } end }
WorldMotionData = { reconcile = function() return {} end }
local wrapped = GameSaves.continuePreparedTitle ~= before and 1 or 0
io.write("WRAPPED " .. wrapped .. "\n")
GameSaves.continuePreparedTitle({ candidate = candidate })
io.write(string.format("PLACE %s %d %d %s\n", place.zone_id, place.x, place.y, place.facing))
"""


def reference():
    raw = os.environ.get("POKERED_REFERENCE_DIR")
    if not raw:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    path = Path(raw)
    if not path.is_dir():
        raise RuntimeError("POKERED_REFERENCE_DIR is not a directory")
    revision = subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION:
        raise AssertionError(revision)
    return path


class HallContinueBootTests(unittest.TestCase):
    def test_harness_import_still_warps_a_hall_save_to_pallet(self):
        ref = reference()
        warps = (ref / "data/maps/special_warps.asm").read_text(encoding="utf-8")
        self.assertIn("fly_warp PALLET_TOWN,      5,  6", warps)
        menu = (ref / "engine/menus/main_menu.asm").read_text(encoding="utf-8")
        pressed = menu.split(".pressedA", 1)[1].split("InitOptions:", 1)[0]
        self.assertIn("ld a, [wNumHoFTeams]", pressed)
        self.assertIn("cp HALL_OF_FAME", pressed)
        self.assertIn("jp SpecialEnterMap", pressed)
        completed = subprocess.run(
            ["lua5.4", "-", str(ROOT)], input=HOST, text=True, capture_output=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        facts = {}
        for line in completed.stdout.splitlines():
            key, _, rest = line.partition(" ")
            facts[key] = rest
        self.assertEqual(facts["WRAPPED"], "1", completed.stdout)
        zone, x, y, facing = facts["PLACE"].split()
        self.assertEqual((zone, int(x), int(y), facing), SPAWN, completed.stdout)
        self.assertNotEqual((zone, int(x), int(y), facing), HALL)


if __name__ == "__main__":
    unittest.main()
