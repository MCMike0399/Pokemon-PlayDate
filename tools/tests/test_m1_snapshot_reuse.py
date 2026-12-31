#!/usr/bin/env python3
"""A kept diagnostics snapshot stays put when the next call sees a new player tile.

The harness encodes a command result and also retains that table in `entries`.
The next snapshot must not rewrite the retained record, and it must not allocate
another top-level graph. Counting the new tables reachable from the return is
the allocation check.
"""

from tools.tests import _env as host_env

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROBE_PATH = Path.home() / ".cache/pokemon-tmp/m1-hmem3/snapshot-reuse-probe.lua"

PROBE = r"""
local failures = {}
local function check(cond, message)
    if not cond then failures[#failures + 1] = message end
end

playdate = { graphics = { sprite = {} } }
function playdate.getCurrentTimeMilliseconds() return 1000 end
function playdate.graphics.sprite.spriteCount() return 2 end

local display = { offsetX = 0, offsetY = 0, scale = 1, inverted = false, mosaicX = 0, mosaicY = 0, backgroundColor = 1 }
local motionSnap = { actors = 0 }
local actorMotion = { state = "idle" }
local worldRng = { stream = "world" }
local actorData = { actors = 0 }
local storage = { items = 0 }
local flags = { story = false }
local dex = { seen = 0 }
local slotsView = { count = 0 }
local infoSnap = { phase = "closed" }
local heldSnap = { phase = "closed" }
local pcSnap = { phase = "closed" }
local evoSnap = { phase = "closed" }
local rulesSnap = { step = 1 }

HarnessCapture = {
    tick = 3,
    phase = "completed",
    display = function() return display end,
}
DEBUG_FLAGS = { noEncounters = true, showGrid = false, showFPS = false }
ItemData = { definitions = {} }
Story = { get = function() return { stage = "intro", starter = "none", rivalStarter = "none", rivalOutcome = nil } end }
RulesRNG = { snapshot = function() return rulesSnap end }
getCurrentZoneKey = function() return "kanto_viridian_forest" end
local tileRow = {}
tileRow[5] = 12
currentZone = { tiles = { tileRow }, stableID = "pokered:VIRIDIAN_FOREST" }

local function state(extra)
    local value = extra or {}
    function value:getSnapshot() return infoSnap end
    return value
end

local overworld = { sub = { getCurrent = function() return "explore" end } }
local battleState = { battle = nil }
local dialogState = {
    generation = 1,
    dialog = { isActive = false, currentLine = 1, lines = { "" }, charIndex = 0 },
}
local partyState = { phase = "closed", getInfoSnapshot = function() return infoSnap end }
local bagState = { phase = "closed", getHeldSnapshot = function() return heldSnap end }
local pcState = { getSnapshot = function() return pcSnap end }
local evolutionState = { getSnapshot = function() return evoSnap end }
local states = {
    overworld = overworld,
    battle = battleState,
    dialog = dialogState,
    party = partyState,
    bag = bagState,
    pc = pcState,
    evolution = evolutionState,
}
local machine = {}
function machine:current() return overworld end
function machine:get(name) return states[name] end
function machine:getCurrent() return "overworld" end
function machine:stackNames() return "overworld" end
function machine:depth() return 1 end
function machine:is(name) return self:getCurrent() == name end

local inventory = {
    diagnosticToken = function() return "slots", 0 end,
    slots = function() return slotsView end,
    quantity = function() return 0 end,
}
local partyApi = {
    members = function() return {} end,
    activeIndex = function() return 1 end,
}
local session = {}
function session:diagnosticToken() return 1, "quest", "trainers", 1, "dex" end
function session:inventory() return inventory end
function session:party() return partyApi end
function session:flags() return flags end
function session:pokedex() return dex end
function session:itemStorage() return { toData = function() return storage end } end
function session:checkpoint() return "forest-entry" end
function session:worldRngData() return worldRng end
function session:actorData() return actorData end

local npc = {
    name = "Bug Catcher", gridX = 1, gridY = 2, x = 16, y = 32, facing = "up",
    def = { source_event_id = "pokered:VIRIDIAN_FOREST:1" },
    hasInteracted = false, interacted = false,
}
local game = {
    machine = machine,
    player = {
        gridX = 4, gridY = 0, x = 64, y = 0, facing = "left", isMoving = false,
        isJumping = false, jumpOffset = 0, moveFrames = 0, groundPixelX = 64, groundPixelY = 0,
        lastTraversalBlock = nil, pendingEdgeDoor = nil,
    },
    npcManager = {
        npcs = { npc },
        motion = {
            snapshot = function() return motionSnap end,
            actor = function() return actorMotion end,
        },
    },
    lastEncounterSession = nil,
    lastEncounterAttempt = nil,
    session = session,
    lastFieldItem = nil,
    camera = { x = 10, y = 20 },
    lastBattleOutcome = nil,
    getPlayerPokemon = function() return nil end,
    recentTransitions = function() return "" end,
}

dofile("Source/dev/diagnostics.lua")

local function walk(value, seen)
    if type(value) ~= "table" or seen[value] then return 0 end
    seen[value] = true
    local count = 1
    for key, child in pairs(value) do
        count = count + walk(key, seen) + walk(child, seen)
    end
    return count
end

local function freeze(value, seen)
    if type(value) ~= "table" then return value end
    local found = seen[value]
    if found then return found end
    local copy = {}
    seen[value] = copy
    for key, child in pairs(value) do
        copy[freeze(key, seen)] = freeze(child, seen)
    end
    return copy
end

local function markSlots(seen)
    local index = 1
    while true do
        local name, value = debug.getupvalue(HarnessDiagnostics.snapshot, index)
        if not name then return false end
        if name == "snapshotSlots" then
            for slotIndex = 1, #value do
                walk(value[slotIndex].root, seen)
            end
            return true
        end
        index = index + 1
    end
end

-- spillEntry encodes, then entries keeps that one table.
local first = HarnessDiagnostics.snapshot(game)
local entry = { snapshot = first }
local encoded = freeze(entry, {})
local entries = { entry }
local kept = entries[1].snapshot
local oldX = kept.player.x
local seen = {}
if not markSlots(seen) then walk(first, seen) end
game.player.gridX = oldX + 1
local second = HarnessDiagnostics.snapshot(game)
local added = walk(second, seen)

check(encoded.snapshot.player.x == oldX, "encoded record changed")
check(kept.player.x == oldX, "kept snapshot changed from " .. tostring(oldX) .. " to " .. tostring(kept.player.x))
check(second.player.x == oldX + 1, "second snapshot missed the player change")
check(kept.player.y == 0 and second.player.y == 0, "player y drifted")
check(kept.zone == "kanto_viridian_forest" and second.zone == "kanto_viridian_forest", "zone drifted")
check(added == 0, "second snapshot allocated " .. tostring(added) .. " new tables")
print(string.format("kept=%s second=%s added=%s", tostring(kept.player.x), tostring(second.player.x), tostring(added)))
if #failures > 0 then
    io.stderr:write(table.concat(failures, "\n") .. "\n")
    os.exit(1)
end
print("reuse-ok")
"""


class SnapshotReuseTests(unittest.TestCase):
    def test_kept_snapshot_survives_the_next_call_without_a_new_graph(self):
        PROBE_PATH.parent.mkdir(parents=True, exist_ok=True)
        PROBE_PATH.write_text(PROBE)
        completed = subprocess.run(
            [host_env.lua_binary(), str(PROBE_PATH)],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("reuse-ok", completed.stdout)
        self.assertIn("added=0", completed.stdout)
