#!/usr/bin/env python3
"""Journey-profile trace rows.

A burst of one-frame press and wait commands must not write a full trace
snapshot on every completion. A periodic row keeps the reader field set and
is written on a 60-frame sample. An await, an assert, a snapshot, a state
read, a shot, or an observe still returns the full graph, and so does the
request's final snapshot.
"""

from tools.tests import _env as host_env

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROBE_PATH = Path.home() / ".cache/pokemon-tmp/m1-hcadence/cadence-probe.lua"

PROBE = r"""
local failures = {}
local function check(cond, message)
    if not cond then failures[#failures + 1] = message end
end

local function skipSpace(text, i)
    while i <= #text do
        local ch = text:sub(i, i)
        if ch ~= " " and ch ~= "\n" and ch ~= "\r" and ch ~= "\t" then break end
        i = i + 1
    end
    return i
end

local parseValue

local function parseString(text, i)
    i = i + 1
    local out = {}
    while i <= #text do
        local ch = text:sub(i, i)
        if ch == '"' then return table.concat(out), i + 1 end
        if ch == "\\" then
            local esc = text:sub(i + 1, i + 1)
            if esc == "n" then out[#out + 1] = "\n"
            elseif esc == "r" then out[#out + 1] = "\r"
            elseif esc == "t" then out[#out + 1] = "\t"
            else out[#out + 1] = esc end
            i = i + 2
        else
            out[#out + 1] = ch
            i = i + 1
        end
    end
    error("unterminated string")
end

local function parseNumber(text, i)
    local start = i
    while i <= #text and text:sub(i, i):match("[%d%.%-]") do i = i + 1 end
    return tonumber(text:sub(start, i - 1)), i
end

parseValue = function(text, i)
    i = skipSpace(text, i)
    local ch = text:sub(i, i)
    if ch == '"' then return parseString(text, i) end
    if ch == "-" or ch:match("%d") then return parseNumber(text, i) end
    if text:sub(i, i + 3) == "true" then return true, i + 4 end
    if text:sub(i, i + 4) == "false" then return false, i + 5 end
    if text:sub(i, i + 3) == "null" then return nil, i + 4 end
    if ch == "[" then
        local value, n = {}, 0
        i = skipSpace(text, i + 1)
        if text:sub(i, i) == "]" then return value, i + 1 end
        while true do
            local item, nextI = parseValue(text, i)
            n = n + 1
            value[n] = item
            i = skipSpace(text, nextI)
            local mark = text:sub(i, i)
            if mark == "]" then return value, i + 1 end
            if mark ~= "," then error("array comma") end
            i = i + 1
        end
    end
    if ch == "{" then
        local value = {}
        i = skipSpace(text, i + 1)
        if text:sub(i, i) == "}" then return value, i + 1 end
        while true do
            i = skipSpace(text, i)
            local key, nextI = parseString(text, i)
            i = skipSpace(text, nextI)
            if text:sub(i, i) ~= ":" then error("object colon") end
            local item, after = parseValue(text, i + 1)
            value[key] = item
            i = skipSpace(text, after)
            local mark = text:sub(i, i)
            if mark == "}" then return value, i + 1 end
            if mark ~= "," then error("object comma") end
            i = i + 1
        end
    end
    error("bad json at " .. i)
end

local function decode(text)
    local value = parseValue(text, 1)
    return value
end

local function encodeString(value)
    return '"' .. value:gsub("\\", "\\\\"):gsub('"', '\\"'):gsub("\n", "\\n") .. '"'
end

local function isArray(value)
    local count, maxIndex = 0, 0
    for key in pairs(value) do
        if type(key) ~= "number" or key < 1 or key % 1 ~= 0 then return false end
        count = count + 1
        if key > maxIndex then maxIndex = key end
    end
    return maxIndex == count
end

local encode

local function encodeArray(value)
    local parts = {}
    for index = 1, #value do parts[index] = encode(value[index]) end
    return "[" .. table.concat(parts, ",") .. "]"
end

local function encodeObject(value)
    local parts = {}
    for key, item in pairs(value) do
        parts[#parts + 1] = encodeString(tostring(key)) .. ":" .. encode(item)
    end
    table.sort(parts)
    return "{" .. table.concat(parts, ",") .. "}"
end

encode = function(value)
    local kind = type(value)
    if kind == "nil" then return "null" end
    if kind == "boolean" then return value and "true" or "false" end
    if kind == "number" then return string.format("%.0f", value) end
    if kind == "string" then return encodeString(value) end
    if kind == "table" then
        if isArray(value) then return encodeArray(value) end
        return encodeObject(value)
    end
    error("cannot encode " .. kind)
end

local storage = {}
local traceEvents = {}

local function openFile(path, mode)
    if mode == "r" then
        local data = storage[path]
        if data == nil then return nil, "missing" end
        local cursor = 1
        local file = {}
        function file:read(nbytes)
            if cursor > #data then return nil end
            local take = nbytes or (#data - cursor + 1)
            local chunk = data:sub(cursor, cursor + take - 1)
            cursor = cursor + #chunk
            return chunk
        end
        function file:readline()
            if cursor > #data then return nil end
            local nl = data:find("\n", cursor, true)
            if not nl then
                local line = data:sub(cursor)
                cursor = #data + 1
                return line
            end
            local line = data:sub(cursor, nl - 1)
            cursor = nl + 1
            return line
        end
        function file:close() return true end
        function file:write() error("read only") end
        return file
    end
    local appending = mode == "a"
    local buffer = appending and (storage[path] or "") or ""
    local file = { _trace = path == "trace.jsonl" }
    function file:write(text)
        buffer = buffer .. tostring(text)
        storage[path] = buffer
        return #tostring(text)
    end
    function file:close()
        storage[path] = buffer
        return true
    end
    function file:read() return nil end
    function file:readline() return nil end
    return file
end

playdate = {
    isSimulator = true,
    file = {
        kFileRead = "r",
        kFileWrite = "w",
        kFileAppend = "a",
        exists = function(path) return storage[path] ~= nil end,
        getSize = function(path) return storage[path] and #storage[path] or 0 end,
        delete = function(path) storage[path] = nil; return true end,
        rename = function(from, to) storage[to] = storage[from]; storage[from] = nil; return true end,
        open = openFile,
    },
    getCurrentTimeMilliseconds = function() return 1000 end,
}
function import() end

json = {
    encode = encode,
    decode = decode,
    encodeToFile = function(file, _, value)
        if file._trace then traceEvents[#traceEvents + 1] = value end
        file:write(encode(value))
    end,
}

HarnessBuild = {
    enabled = true,
    journey_profile = true,
    protocol = 1,
    build_id = "cadence-build",
    session_id = "cadence-session",
    sdk_version = "3.1.2",
}

local fullCalls = 0
HarnessDiagnostics = {}
function HarnessDiagnostics.snapshot(game)
    fullCalls = fullCalls + 1
    return {
        full = true,
        seq = fullCalls,
        player = {
            x = game.player.gridX,
            y = game.player.gridY,
            facing = game.player.facing,
            moving = game.player.isMoving,
            settled = not game.player.isMoving,
        },
        zone = "kanto_viridian_forest",
        zone_id = "pokered:VIRIDIAN_FOREST",
        root = "overworld",
        session = { mark = game.player.gridX, checkpoint = { map = "forest", x = game.player.gridX, y = game.player.gridY } },
    }
end
function HarnessDiagnostics.lookup(snapshot, path)
    if path == "player.x" then return snapshot.player and snapshot.player.x end
    return nil
end
function HarnessDiagnostics.observe() return {} end

Autopilot = { catalog = nil }
function Autopilot.beginFrame() end
function Autopilot.afterFrame() end
function Autopilot.resetControls() end
function Autopilot.isRecording() return false end
function Autopilot.inputSnapshot() return { held = {}, pressed = {}, released = {} } end
function Autopilot.takeResults() return {} end
function Autopilot.step(cmd, game)
    local name = cmd[1]
    if name == "press" then
        if cmd[2] == "right" then game.player.gridX = game.player.gridX + 1 end
        if cmd[2] == "left" then game.player.gridX = game.player.gridX - 1 end
        return true
    end
    if name == "wait" then
        if cmd.left == nil then cmd.left = tonumber(cmd[2]) or 1 end
        cmd.left = cmd.left - 1
        return cmd.left <= 0
    end
    if name == "state" or name == "gamestate" or name == "pokemon" then return true end
    return false
end

HarnessCapture = { tick = 0, phase = "" }
function HarnessCapture.recent() end
function HarnessCapture.write() end
function HarnessCapture.manifest() return {} end
RulesRNG = { toData = function() return { stream = 1 } end }
function getCurrentZoneKey() return "kanto_viridian_forest" end
currentZone = { stableID = "pokered:VIRIDIAN_FOREST" }

local sub = { getCurrent = function() return "explore" end, on = function() end }
local overworld = { sub = sub, on = function() end }
local battleState = { battle = nil, on = function() end }
local trainer = { id = "forest-trainer" }
local machine = {
    on = function() end,
    depth = function() return 1 end,
    getCurrent = function() return "overworld" end,
    get = function(_, name)
        if name == "overworld" then return overworld end
        if name == "battle" then return battleState end
        return { on = function() end }
    end,
}
local game = {
    machine = machine,
    player = {
        gridX = 18, gridY = 37, facing = "down", isMoving = false, pendingEdgeDoor = nil,
    },
    npcManager = {
        npcs = { trainer },
        motion = {
            actor = function(_, who)
                if who ~= trainer then return nil end
                return { phase = "ready", x = 4, y = 5, facing = "down" }
            end,
        },
    },
}

dofile("Source/dev/harness.lua")

local function fullTraceCount()
    local count = 0
    for _, event in ipairs(traceEvents) do
        local snapshot = event.snapshot
        if type(snapshot) == "table" and snapshot.full == true then count = count + 1 end
    end
    return count
end

local function sortedKeys(value)
    if type(value) ~= "table" then return "" end
    local names = {}
    for key in pairs(value) do names[#names + 1] = tostring(key) end
    table.sort(names)
    return table.concat(names, ",")
end

local slimSnapshotKeys = "performance,player,root,world_motion,zone_id"

local function checkSlim(event, expectedX, label)
    check(type(event) == "table", label .. " missing trace row")
    if type(event) ~= "table" then return end
    check(sortedKeys(event) == "active_id,build_id,command,input,protocol,session_id,snapshot,tick,time_ms,transitions",
        label .. " envelope " .. sortedKeys(event))
    check(type(event.tick) == "number" and type(event.time_ms) == "number", label .. " tick or time")
    check(sortedKeys(event.input) == "held,pressed,released", label .. " input " .. sortedKeys(event.input))
    check(type(event.transitions) == "table", label .. " transitions")
    local snap = event.snapshot
    check(type(snap) == "table", label .. " snapshot")
    if type(snap) ~= "table" then return end
    check(sortedKeys(snap) == slimSnapshotKeys, label .. " snapshot keys " .. sortedKeys(snap))
    check(snap.full ~= true and snap.session == nil and snap.npcs == nil and snap.party == nil,
        label .. " periodic row carried a diagnostics field")
    check(snap.root == "overworld", label .. " root")
    check(snap.zone_id == "pokered:VIRIDIAN_FOREST", label .. " zone_id")
    local player = snap.player
    check(sortedKeys(player) == "settled,x,y", label .. " player keys " .. sortedKeys(player))
    check(type(player) == "table" and player.x == expectedX and player.y == 37 and player.settled == true,
        label .. " player x " .. tostring(type(player) == "table" and player.x))
    local perf = snap.performance
    check(sortedKeys(perf) == "heap_kib" and type(perf) == "table" and type(perf.heap_kib) == "number",
        label .. " heap")
    local motion = snap.world_motion
    check(sortedKeys(motion) == "live,paused", label .. " motion keys " .. sortedKeys(motion))
    check(type(motion) == "table" and motion.paused == false, label .. " paused")
    local live = type(motion) == "table" and motion.live or nil
    check(sortedKeys(live) == "actors", label .. " live keys")
    local actor = type(live) == "table" and type(live.actors) == "table" and live.actors[1] or nil
    check(type(actor) == "table" and sortedKeys(actor) == "phase" and actor.phase == "ready",
        label .. " phase " .. sortedKeys(actor))
end

local function checkFull(result, label, expectedX)
    check(result ~= nil and result.status == "ok", label .. " " .. tostring(result and result.error))
    local snap = result and result.snapshot
    check(type(snap) == "table" and snap.full == true, label .. " was not a full snapshot")
    if type(snap) ~= "table" then return end
    check(sortedKeys(snap) ~= slimSnapshotKeys, label .. " used the periodic key set")
    check(snap.player and snap.player.x == expectedX, label .. " x")
    check(snap.session and snap.session.mark == expectedX, label .. " session")
    check(snap.session and snap.session.checkpoint and snap.session.checkpoint.map == "forest",
        label .. " save")
end

local function runRequest(id, commands, frames)
    storage["request.json"] = encode({
        protocol = 1,
        build_id = "cadence-build",
        session_id = "cadence-session",
        id = id,
        max_frames = 18000,
        commands = commands,
    })
    for _ = 1, frames do
        Harness.beforeFrame(game)
        Harness.afterFrame(game)
    end
    local body = storage["result.json"]
    if type(body) ~= "string" then return nil, "missing result" end
    return decode(body)
end

local burst = {}
for _ = 1, 45 do
    burst[#burst + 1] = "press left"
    burst[#burst + 1] = "wait 1"
    burst[#burst + 1] = "press right"
    burst[#burst + 1] = "wait 1"
end
local burstResult = runRequest("cadence-burst", burst, #burst)
check(burstResult ~= nil, "burst produced no result")
if burstResult then
    check(burstResult.status == "ok", "burst status " .. tostring(burstResult.status) .. " " .. tostring(burstResult.error))
    local rows = burstResult.results or {}
    check(#rows == #burst, "burst results " .. tostring(#rows))
    local first = rows[1]
    check(type(first) == "table" and type(first.snapshot) == "table", "first result has no snapshot")
    if type(first) == "table" and type(first.snapshot) == "table" then
        check(type(first.snapshot.player) == "table" and type(first.snapshot.player.x) == "number",
            "reported press result lost its player")
    end
end
local burstFrames = #burst
local allowed = 1 + math.floor(burstFrames / 30)
local burstTrace = fullTraceCount()
check(burstTrace <= allowed,
    "quick press/wait completions wrote " .. burstTrace .. " full trace snapshots in "
    .. burstFrames .. " frames; the 30-frame sample allows " .. allowed)

local expectedTicks = { 1, 60, 120, 180 }
local expectedX = { 17, 18, 18, 18 }
check(#traceEvents == #expectedTicks, "periodic rows " .. tostring(#traceEvents))
for index, want in ipairs(expectedTicks) do
    local event = traceEvents[index]
    check(event and event.tick == want, "periodic tick " .. tostring(event and event.tick) .. " wanted " .. want)
    checkSlim(event, expectedX[index], "tick " .. tostring(want))
end
if burstResult and type(burstResult.snapshot) == "table" then
    check(burstResult.snapshot.full == true, "request-final snapshot was not the full graph")
    check(sortedKeys(burstResult.snapshot) ~= slimSnapshotKeys, "request-final used the periodic key set")
    check(burstResult.snapshot.session and burstResult.snapshot.session.checkpoint
        and burstResult.snapshot.session.checkpoint.map == "forest", "request-final lost its save fields")
    local sameFrame = traceEvents[#traceEvents]
    check(sameFrame and sameFrame.tick == 180 and sameFrame.snapshot and sameFrame.snapshot.full ~= true,
        "the periodic row on the final frame shared the full graph")
end
if burstResult and type(burstResult.results) == "table" and type(burstResult.results[1]) == "table" then
    local early = burstResult.results[1].snapshot
    check(type(early) == "table" and early.full ~= true and early.zone == "kanto_viridian_forest",
        "an intermediate press lost its settled zone")
    check(sortedKeys(early) ~= slimSnapshotKeys, "an intermediate press used the periodic key set")
end
local wire = storage["trace.jsonl"]
if type(wire) == "string" then
    local line = wire:match("^[^\n]+")
    local decoded = line and decode(line) or nil
    local snap = type(decoded) == "table" and decoded.snapshot or nil
    check(sortedKeys(snap) == slimSnapshotKeys, "encoded periodic row keys " .. sortedKeys(snap))
    local player = type(snap) == "table" and snap.player or nil
    check(type(player) == "table" and player.x == 17, "encoded player.x")
    local motion = type(snap) == "table" and snap.world_motion or nil
    local actors = type(motion) == "table" and type(motion.live) == "table" and motion.live.actors or nil
    local actor = type(actors) == "table" and actors[1] or nil
    check(type(actor) == "table" and actor.phase == "ready", "encoded actor phase")
end

local awaitX = game.player.gridX + 1
local awaited = runRequest("cadence-await", {
    "press right",
    { op = "await", path = "player.x", equals = awaitX, frames = 2 },
}, 2)
check(awaited ~= nil and awaited.status == "ok", "await request " .. tostring(awaited and awaited.error))
if awaited and type(awaited.snapshot) == "table" then
    check(awaited.snapshot.full == true, "await result was not a fresh full snapshot")
    check(awaited.snapshot.player and awaited.snapshot.player.x == awaitX,
        "await saw x " .. tostring(awaited.snapshot.player and awaited.snapshot.player.x) .. " wanted " .. awaitX)
    check(awaited.snapshot.session and awaited.snapshot.session.mark == awaitX,
        "await session mark is stale")
end

local assertX = game.player.gridX + 1
local asserted = runRequest("cadence-assert", {
    "press right",
    { op = "assert", path = "player.x", equals = assertX, frames = 2 },
}, 2)
check(asserted ~= nil and asserted.status == "ok", "assert request " .. tostring(asserted and asserted.error))
if asserted and type(asserted.snapshot) == "table" then
    check(asserted.snapshot.player and asserted.snapshot.player.x == assertX,
        "assert saw x " .. tostring(asserted.snapshot.player and asserted.snapshot.player.x))
end

local stateX = game.player.gridX + 1
local state = runRequest("cadence-state", { "press right", { op = "snapshot" } }, 2)
check(state ~= nil and state.status == "ok", "state request " .. tostring(state and state.error))
if state and type(state.snapshot) == "table" then
    check(state.snapshot.full == true, "state request result was not a fresh full snapshot")
    check(state.snapshot.player and state.snapshot.player.x == stateX,
        "state request saw x " .. tostring(state.snapshot.player and state.snapshot.player.x) .. " wanted " .. stateX)
end

local readX = game.player.gridX
local stateRead = runRequest("cadence-state-op", { { op = "state" } }, 1)
checkFull(stateRead, "state", readX)
local shotRead = runRequest("cadence-shot", { { op = "shot", args = { "pose" } } }, 1)
checkFull(shotRead, "shot", readX)
local observeRead = runRequest("cadence-observe", { { op = "observe", args = { "owners" } } }, 1)
checkFull(observeRead, "observe", readX)
local gameState = runRequest("cadence-gamestate", { { op = "gamestate" } }, 1)
checkFull(gameState, "gamestate", readX)
local pokemonRead = runRequest("cadence-pokemon", { { op = "pokemon" } }, 1)
checkFull(pokemonRead, "pokemon", readX)
if awaited and type(awaited.results) == "table" and type(awaited.results[1]) == "table" then
    check(awaited.results[1].snapshot and awaited.results[1].snapshot.full == true,
        "a read request's earlier command lost the full graph")
end

local laterTrace = fullTraceCount() - burstTrace
check(laterTrace == 0, "await/assert/state frames wrote " .. laterTrace .. " extra trace snapshots")

print("fullTrace=" .. burstTrace .. " allowed=" .. allowed .. " frames=" .. burstFrames)
print("SLIM_KEYS=" .. slimSnapshotKeys)
print("awaitX=" .. tostring(awaited and awaited.snapshot and awaited.snapshot.player and awaited.snapshot.player.x))
print("assertX=" .. tostring(asserted and asserted.snapshot and asserted.snapshot.player and asserted.snapshot.player.x))
print("stateX=" .. tostring(state and state.snapshot and state.snapshot.player and state.snapshot.player.x))
if #failures > 0 then
    for _, message in ipairs(failures) do print("FAIL " .. message) end
    os.exit(1)
end
print("CADENCE_OK")
print("SLIM_OK")
"""


class HarnessCadenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        PROBE_PATH.parent.mkdir(parents=True, exist_ok=True)
        PROBE_PATH.write_text(PROBE)
        cls.completed = subprocess.run(
            [host_env.lua_binary(), str(PROBE_PATH)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_quick_press_waits_trace_once_per_30_frames_and_the_next_read_is_fresh(self):
        detail = self.completed.stdout + self.completed.stderr
        self.assertEqual(self.completed.returncode, 0, detail)
        self.assertIn("CADENCE_OK", self.completed.stdout)

    def test_periodic_trace_rows_keep_the_slim_key_set_and_reads_stay_full(self):
        detail = self.completed.stdout + self.completed.stderr
        self.assertEqual(self.completed.returncode, 0, detail)
        self.assertIn("SLIM_OK", self.completed.stdout)
        self.assertIn("SLIM_KEYS=performance,player,root,world_motion,zone_id", self.completed.stdout)


if __name__ == "__main__":
    unittest.main()
