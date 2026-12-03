"""Cerulean rocket thief coordinates still start a failed event.

pret/pokered af519899 scripts/CeruleanCity.asm CeruleanCityDefaultScript
checks EVENT_BEAT_CERULEAN_ROCKET_THIEF and skips CeruleanCityCoords1
(30, 7) and (30, 9) when that event is set. scripts/CeruleanCity_2.asm
CeruleanHideRocket then hides the object with TOGGLE_CERULEAN_ROCKET.

Lane H's continue save artifacts/lane-h/cerulean-thief-seq5.json
(sequence 5, checksum 9ad49dae, on cursor/lane-h-postgame 49d167bd)
has TOGGLE_CERULEAN_ROCKET set, no EVENT_BEAT_CERULEAN_ROCKET_THIEF, and
no trainerFlags entry for pokered:CERULEAN_CITY:objects:2. Three steps
east of the trashed-house landing reach Cerulean (30, 9). The root
becomes event, the box says the event could not complete, and A returns
to the overworld for one frame before the next explore dispatches the
thief again.

CeruleanRoutes.check only asks trainerDefeated. This host probe builds
that save's flag state, plus the beat event on its own, and stands on
both coordinate tiles. An unbeaten, visible rocket must still start.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.tests.test_lane_d_endgame import lua_literal

ROOT = Path(__file__).resolve().parents[2]
THIEF = "pokered:CERULEAN_CITY:objects:2"
REVISION = "af519899719f0754965776faac0e836a3b906e6d"

PROBE = r"""
json = { decodeFile = function()
    return { schema = 1, source_revision = revision, triggers = triggers }
end }
SourceMaps = {
    nameForID = function() return "CeruleanCity" end,
    entry = function() return { padding = 0 } end,
}
local dispatched
SourceEvents = { dispatch = function(_, id) dispatched = id; return true end }
currentZone = { stableID = "pokered:CERULEAN_CITY" }
dofile(module_path)
local function session(flags, trainers)
    return {
        introStage = function() return "done" end,
        getIntro = function() return { stage = "done" } end,
        hasBadge = function() return true end,
        trainerDefeated = function(_, id) return trainers[id] == true end,
        questFlag = function(_, name) return flags[name] == true end,
    }
end
local function stand(flags, trainers, x, y)
    dispatched = nil
    local game = {
        machine = { getCurrent = function() return "overworld" end },
        session = session(flags, trainers),
        player = { gridX = x, gridY = y, isMoving = false },
    }
    return CeruleanRoutes.check(game), dispatched
end
local function quiet(name, flags, trainers, x, y)
    local fired, id = stand(flags, trainers, x, y)
    if fired or id then
        error(name .. " retriggered " .. tostring(id) .. " at " .. x .. "," .. y)
    end
end
local function thief(name, flags, trainers, x, y)
    local _, id = stand(flags, trainers, x, y)
    if id ~= CeruleanRoutes.THIEF then
        error(name .. " should start the thief at " .. x .. "," .. y .. ", got " .. tostring(id))
    end
end
local none, hidden, beaten = {}, { TOGGLE_CERULEAN_ROCKET = true }, { EVENT_BEAT_CERULEAN_ROCKET_THIEF = true }
local open = {}
thief("unbeaten", none, open, 30, 7)
thief("unbeaten", none, open, 30, 9)
quiet("lane-h hidden", hidden, open, 30, 7)
quiet("lane-h hidden", hidden, open, 30, 9)
quiet("beat event", beaten, open, 30, 7)
quiet("beat event", beaten, open, 30, 9)
quiet("off the tiles", hidden, open, 27, 9)
local defeated = {}
defeated[CeruleanRoutes.THIEF] = true
quiet("trainer flag", none, defeated, 30, 9)
local rival = triggers.cerulean[1]
local _, id = stand(hidden, open, rival.x, rival.y)
if id ~= CeruleanRoutes.RIVAL then
    error("hidden rocket blocked the rival trigger, got " .. tostring(id))
end
print("cerulean-thief-trigger-ok")
"""


def pokered():
    reference = os.environ.get("POKERED_REFERENCE_DIR")
    if not reference:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    return Path(reference)


def lua_binary():
    for candidate in (shutil.which("lua5.4"), shutil.which("lua"), "/tmp/lua54/bin/lua5.4"):
        if candidate and Path(candidate).is_file():
            return candidate
    raise AssertionError("Lua 5.4 is required")


class CeruleanThiefTriggerTests(unittest.TestCase):
    def test_pokered_skips_coords_after_the_beat_event(self):
        asm = (pokered() / "scripts/CeruleanCity.asm").read_text().splitlines()
        start = asm.index("CeruleanCityDefaultScript:")
        check = next(i for i in range(start, start + 12) if asm[i].strip() == "CheckEvent EVENT_BEAT_CERULEAN_ROCKET_THIEF")
        window = [line.strip() for line in asm[check:check + 5]]
        self.assertEqual(window, [
            "CheckEvent EVENT_BEAT_CERULEAN_ROCKET_THIEF",
            "jr nz, .skipRocketThiefEncounter",
            "ld hl, CeruleanCityCoords1",
            "call ArePlayerCoordsInArray",
            "jr nc, .skipRocketThiefEncounter",
        ])
        coords = asm.index("CeruleanCityCoords1:")
        self.assertEqual(asm[coords + 1].strip(), "dbmapcoord 30,  7")
        self.assertEqual(asm[coords + 2].strip(), "dbmapcoord 30,  9")
        hide = (pokered() / "scripts/CeruleanCity_2.asm").read_text().splitlines()
        rocket = hide.index("\tld a, TOGGLE_CERULEAN_ROCKET")
        self.assertEqual(hide[rocket + 2].strip(), "predef HideObject")
        scenes = json.loads((ROOT / "Source/data/ceruleanRoutes/scenes.json").read_text())
        self.assertEqual(scenes["triggers"]["thief"], [{"x": 30, "y": 7}, {"x": 30, "y": 9}])
        maps = json.loads((ROOT / "Source/data/sourceMaps.json").read_text())
        self.assertEqual(maps["maps"]["CeruleanCity"]["padding"], 0)
        note = (ROOT / "tools/notes/lane-e-cerulean-thief-trigger.patch").read_text()
        self.assertIn("EVENT_BEAT_CERULEAN_ROCKET_THIEF", note)
        self.assertIn("TOGGLE_CERULEAN_ROCKET", note)
        self.assertIn("docs/validation/coverage-current.json", note)
        self.assertNotIn("MallocPoolSize", note)

    def test_beaten_or_hidden_rocket_does_not_retrigger(self):
        scenes = json.loads((ROOT / "Source/data/ceruleanRoutes/scenes.json").read_text())
        check = (ROOT / "Source/game/ceruleanRoutes.lua").read_text()
        self.assertIn(THIEF, check)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "probe.lua"
            path.write_text(
                "triggers = " + lua_literal(scenes["triggers"])
                + "\nrevision = " + lua_literal(REVISION)
                + "\nmodule_path = " + json.dumps(str(ROOT / "Source/game/ceruleanRoutes.lua"))
                + "\n" + PROBE)
            completed = subprocess.run(
                [lua_binary(), str(path)], check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("cerulean-thief-trigger-ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
