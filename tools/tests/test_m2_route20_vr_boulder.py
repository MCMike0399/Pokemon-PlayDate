#!/usr/bin/env python3
"""Victory Road 2F boulder 3 follows the pokered toggle.

af519899 data/maps/toggleable_objects.asm marks VICTORYROAD2F_BOULDER3 ON.
InitializeToggleableObjectsFlags sets the hidden bit only for OFF, so a new
game leaves pokered:VICTORY_ROAD_2F:objects:13 shown. scripts/Route23.asm
HideObject sets TOGGLE_VICTORY_ROAD_2F_BOULDER on map load, and
scripts/VictoryRoad3F.asm ShowObject clears it when the 3F boulder falls
through the hole at (23, 15). The save stores that quest flag as a boolean.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOULDER = "pokered:VICTORY_ROAD_2F:objects:13"
FLAG = "TOGGLE_VICTORY_ROAD_2F_BOULDER"
HOLE_EVENT = "EVENT_VICTORY_ROAD_3_BOULDER_ON_SWITCH2"

PROBE = r"""
local ROOT = __ROOT__
local SOURCE = ROOT .. "/Source/"
json = {}
function json.decode(text)
    local i, n = 1, #text
    local function peek() return text:sub(i, i) end
    local function skip()
        while i <= n and text:sub(i, i):match("%s") do i = i + 1 end
    end
    local parse
    local function parse_string()
        i = i + 1
        local out = {}
        while i <= n do
            local c = text:sub(i, i)
            if c == '"' then i = i + 1; return table.concat(out) end
            if c == "\\" then
                local esc = text:sub(i + 1, i + 1)
                local simple = {['"']='"', ["\\"]="\\", ["/"]="/", b="\b", f="\f", n="\n", r="\r", t="\t"}
                if esc == "u" then
                    out[#out + 1] = utf8.char(assert(tonumber(text:sub(i + 2, i + 5), 16)))
                    i = i + 6
                else
                    out[#out + 1] = assert(simple[esc], "bad string escape")
                    i = i + 2
                end
            else
                out[#out + 1] = c
                i = i + 1
            end
        end
        error("unterminated string")
    end
    local function parse_number()
        local start = i
        if peek() == "-" then i = i + 1 end
        while text:sub(i, i):match("%d") do i = i + 1 end
        if peek() == "." then
            i = i + 1
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        return math.tointeger(assert(tonumber(text:sub(start, i - 1)))) or tonumber(text:sub(start, i - 1))
    end
    function parse()
        skip()
        local c = peek()
        if c == '"' then return parse_string() end
        if c == "-" or (c and c:match("%d")) then return parse_number() end
        if text:sub(i, i + 3) == "true" then i = i + 4; return true end
        if text:sub(i, i + 4) == "false" then i = i + 5; return false end
        if text:sub(i, i + 3) == "null" then i = i + 4; return nil end
        if c == "[" then
            i = i + 1
            local array = {}
            skip()
            if peek() == "]" then i = i + 1; return array end
            while true do
                array[#array + 1] = parse()
                skip()
                local mark = peek()
                if mark == "]" then i = i + 1; return array end
                assert(mark == ",", "expected comma")
                i = i + 1
            end
        end
        if c == "{" then
            i = i + 1
            local object = {}
            skip()
            if peek() == "}" then i = i + 1; return object end
            while true do
                skip()
                assert(peek() == '"', "expected key")
                local key = parse_string()
                skip()
                assert(peek() == ":", "expected colon")
                i = i + 1
                object[key] = parse()
                skip()
                local mark = peek()
                if mark == "}" then i = i + 1; return object end
                assert(mark == ",", "expected comma")
                i = i + 1
            end
        end
        error("unexpected json at " .. i)
    end
    local value = parse()
    skip()
    assert(i > n, "trailing json")
    return value
end
function json.decodeFile(path)
    local handle = assert(io.open(SOURCE .. path, "r"))
    local text = assert(handle:read("a"))
    handle:close()
    return json.decode(text)
end

dofile(ROOT .. "/tools/tests/playdate_import_stub.lua")
dofile(ROOT .. "/Source/game/endgameStory.lua")

local flags = {}
local session = {}
function session:setQuestFlag(id, value)
    flags[id] = value
    return true
end
function session:questFlag(id)
    return flags[id] or false
end
local game = { session = session }

SourceMaps = {
    nameForID = function(id)
        if id == "pokered:ROUTE_23" then return "Route23" end
        return nil
    end,
    entry = function() return { padding = 0 } end,
}
currentZone = { stableID = "pokered:ROUTE_23" }

local function shown(id)
    local meta = EndgameStory.actorMetadata(id)
    for _, condition in ipairs(meta.visibility or {}) do
        local group = flags
        if (group[condition.id] or false) ~= condition.equals then return false end
    end
    return true
end

local function line(label)
    io.write(label, " ", shown(BOULDER) and "shown" or "hidden",
        " flag=", tostring(flags[FLAG]),
        " hole=", tostring(flags[HOLE_EVENT]), "\n")
end

local meta = EndgameStory.actorMetadata(BOULDER)
local rule = (meta.visibility or {})[1]
io.write("rule ", rule and rule.id or "none", " equals ", tostring(rule and rule.equals), "\n")
line("fresh")
EndgameStory.applyRoom(game)
line("route23")
local hole = EndgameStory.boulderLanded(game, "VictoryRoad3F", 23, 15)
io.write("landed ", hole and (hole.show_toggle or "nil") or "nil", "\n")
line("hole")
EndgameStory.applyRoom(game)
line("route23-again")
"""


def lua_binary():
    for name in ("lua", "lua5.4"):
        found = shutil.which(name)
        if found:
            return found
    raise AssertionError("Lua 5.4 is required")


class VictoryRoadBoulderToggleTests(unittest.TestCase):
    def test_boulder_3_shows_on_the_hole_and_hides_on_route_23(self):
        script = PROBE.replace("__ROOT__", '"' + str(ROOT) + '"')
        script = script.replace("BOULDER", '"' + BOULDER + '"')
        script = script.replace("HOLE_EVENT", '"' + HOLE_EVENT + '"')
        script = script.replace("FLAG", '"' + FLAG + '"')
        completed = subprocess.run(
            [lua_binary(), "-e", script], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        rows = {}
        rule = None
        landed = None
        for line in completed.stdout.splitlines():
            if line.startswith("rule "):
                rule = line
            elif line.startswith("landed "):
                landed = line.split(" ", 1)[1]
            else:
                label, rest = line.split(" ", 1)
                rows[label] = rest
        self.assertEqual(rule, f"rule {FLAG} equals false")
        self.assertEqual(rows["fresh"], "shown flag=nil hole=nil")
        self.assertEqual(rows["route23"], "hidden flag=true hole=false")
        self.assertEqual(landed, FLAG)
        self.assertEqual(rows["hole"], "shown flag=false hole=true")
        self.assertEqual(rows["route23-again"], "hidden flag=true hole=false")


if __name__ == "__main__":
    unittest.main()
