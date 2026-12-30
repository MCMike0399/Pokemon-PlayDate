#!/usr/bin/env python3
"""Early house characters outside Pallet talk through the city door."""
from tools.tests import _env as host_env

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST_PATH = Path("/var/tmp/m2-a0-early-house-host.lua")
PARKED_MAPS = {"pokered:PALLET_TOWN", "pokered:OAKS_LAB", "pokered:BLUES_HOUSE"}
HOUSES = (
    "pokered:PEWTER_NIDORAN_HOUSE",
    "pokered:PEWTER_SPEECH_HOUSE",
    "pokered:VIRIDIAN_NICKNAME_HOUSE",
    "pokered:VIRIDIAN_SCHOOL_HOUSE",
    "pokered:CERULEAN_TRADE_HOUSE",
)
DOORS = {
    "pokered:PEWTER_NIDORAN_HOUSE": "kanto_pewter_nidoran_house",
    "pokered:PEWTER_SPEECH_HOUSE": "kanto_pewter_speech_house",
    "pokered:VIRIDIAN_NICKNAME_HOUSE": "kanto_viridian_nickname_house",
    "pokered:VIRIDIAN_SCHOOL_HOUSE": "kanto_viridian_school_house",
    "pokered:CERULEAN_TRADE_HOUSE": "kanto_cerulean_trade_house",
}
# Fragments are the rendered pages. # becomes the POKÉ glyph and a trailing @ is the terminator.
TALKS = (
    ("pokered:PEWTER_NIDORAN_HOUSE:objects:1", "NIDORAN: Bowbow!", "nidoranM"),
    ("pokered:PEWTER_NIDORAN_HOUSE:objects:2", "NIDORAN sit!", None),
    ("pokered:PEWTER_NIDORAN_HOUSE:objects:3", "Our POK\u00e9MON's an", None),
    ("pokered:PEWTER_SPEECH_HOUSE:objects:1", "POK\u00e9MON learn new", None),
    ("pokered:PEWTER_SPEECH_HOUSE:objects:2", "POK\u00e9MON become", None),
    ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:1", "Coming up with", None),
    ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:2", "My Daddy loves", None),
    ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:3", "SPEARY: Tetweet!", "spearow"),
    ("pokered:VIRIDIAN_NICKNAME_HOUSE:objects:4", "Name: SPEARY", None),
    ("pokered:VIRIDIAN_SCHOOL_HOUSE:objects:1", "Whew! I'm trying", None),
    ("pokered:VIRIDIAN_SCHOOL_HOUSE:objects:2", "blackboard", None),
    ("pokered:CERULEAN_TRADE_HOUSE:objects:1", "trading POK\u00e9MON.", None),
)

HOST = r"""local ROOT = assert(arg[1], "root required")
local COMMAND = assert(arg[2], "command required")
local SOURCE = ROOT .. "/Source/"

local function readAll(path)
    local handle = assert(io.open(path, "rb"))
    local text = assert(handle:read("a"))
    handle:close()
    return text
end

local function decodeJson(text)
    local i, n = 1, #text
    local function peek() return text:sub(i, i) end
    local function skip()
        while i <= n and text:sub(i, i):match("%s") do i = i + 1 end
    end
    local parse
    local function parseString()
        i = i + 1
        local out = {}
        while i <= n do
            local c = text:sub(i, i)
            if c == '"' then i = i + 1; return table.concat(out) end
            if c == "\\" then
                local esc = text:sub(i + 1, i + 1)
                local simple = {['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b", f = "\f", n = "\n", r = "\r", t = "\t"}
                if esc == "u" then
                    out[#out + 1] = utf8.char(assert(tonumber(text:sub(i + 2, i + 5), 16)))
                    i = i + 6
                else
                    out[#out + 1] = assert(simple[esc], "bad escape")
                    i = i + 2
                end
            else
                out[#out + 1] = c
                i = i + 1
            end
        end
        error("unterminated string")
    end
    local function parseNumber()
        local start = i
        if peek() == "-" then i = i + 1 end
        while text:sub(i, i):match("%d") do i = i + 1 end
        if peek() == "." then
            i = i + 1
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        if text:sub(i, i):match("[eE]") then
            i = i + 1
            if text:sub(i, i):match("[+-]") then i = i + 1 end
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        local value = assert(tonumber(text:sub(start, i - 1)))
        return math.tointeger(value) or value
    end
    function parse()
        skip()
        local c = peek()
        if c == '"' then return parseString() end
        if c == "-" or c:match("%d") then return parseNumber() end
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
                assert(peek() == '"', "expected object key")
                local key = parseString()
                skip()
                assert(peek() == ":", "expected colon")
                i = i + 1
                local value = parse()
                if value ~= nil then object[key] = value end
                skip()
                local mark = peek()
                if mark == "}" then i = i + 1; return object end
                assert(mark == ",", "expected comma")
                i = i + 1
            end
        end
        error("unexpected json at " .. tostring(i))
    end
    local value = parse()
    skip()
    assert(i > n, "trailing json")
    return value
end

local function slurp(pathOrFile)
    if type(pathOrFile) == "string" then
        local full = pathOrFile
        if full:sub(1, 1) ~= "/" then full = SOURCE .. full end
        return readAll(full)
    end
    local parts = {}
    while true do
        local chunk = pathOrFile:read(65536)
        if not chunk or chunk == "" then break end
        parts[#parts + 1] = chunk
    end
    return table.concat(parts)
end

json = {}
function json.decode(text) return decodeJson(text) end
function json.decodeFile(pathOrFile) return decodeJson(slurp(pathOrFile)) end

local function encode(value)
    local kind = type(value)
    if value == nil then return "null" end
    if kind == "boolean" then return value and "true" or "false" end
    if kind == "number" then
        local integer = math.tointeger(value)
        if integer then return string.format("%d", integer) end
        return string.format("%.17g", value)
    end
    if kind == "string" then
        return '"' .. value:gsub('[%z\1-\31\\"]', function(char)
            local simple = {['"'] = '\\"', ["\\"] = "\\\\", ["\n"] = "\\n", ["\r"] = "\\r", ["\t"] = "\\t"}
            return simple[char] or string.format("\\u%04x", string.byte(char))
        end) .. '"'
    end
    assert(kind == "table", "unsupported json value")
    local count = 0
    for _ in pairs(value) do count = count + 1 end
    if count == #value then
        local parts = {}
        for index = 1, count do parts[index] = encode(value[index]) end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    local parts = {}
    for key, item in pairs(value) do
        assert(type(key) == "string", "json object keys must be strings")
        parts[#parts + 1] = encode(key) .. ":" .. encode(item)
    end
    table.sort(parts)
    return "{" .. table.concat(parts, ",") .. "}"
end

playdate = {
    graphics = {
        kColorWhite = 1, kColorBlack = 0,
        image = { new = function() return {} end },
        sprite = {
            getAllSprites = function() return {} end,
            update = function() end,
            addDirtyRect = function() end,
        },
        pushContext = function() end, popContext = function() end,
        setDrawOffset = function() end, setColor = function() end, fillRect = function() end,
    },
    file = { kFileRead = 3, kFileWrite = 2, kFileAppend = 4 },
    isSimulator = true,
    display = { setRefreshRate = function() end },
}
gfx = playdate.graphics
function playdate.getCurrentTimeMilliseconds() return 0 end
function playdate.getSecondsSinceEpoch() return 0 end
function playdate.file.open(path)
    local full = path
    if path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    local handle = io.open(full, "rb")
    if not handle then return nil end
    return {
        read = function(_, count)
            local data = count and handle:read(count) or handle:read("a")
            if data == nil then return nil, 0 end
            return data, #data
        end,
        close = function() handle:close() end,
    }
end
function playdate.file.exists(path)
    local full = path
    if path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    local handle = io.open(full, "rb")
    if not handle then return false end
    handle:close()
    return true
end
function playdate.getCrankChange() return 0 end
function playdate.isCrankDocked() return true end
function playdate.buttonJustPressed() return false end

local loaded = {}
local function loadPlaydate(path)
    local source = readAll(path)
    source = source:gsub("([%w_%.]+)%s*([%+%-])=%s*", "%1 = %1 %2 ")
    return assert(load(source, "@" .. path))
end
function import(name)
    if loaded[name] then return end
    loaded[name] = true
    local path = SOURCE .. name .. ".lua"
    local ok, problem = pcall(loadPlaydate, path)
    if not ok then loaded[name] = nil; error(problem) end
    ok, problem = pcall(problem)
    if not ok then loaded[name] = nil; error(problem) end
end

local function flatten(err)
    return tostring(err):gsub("%s+", " ")
end

local function step(label, fn)
    local ok, err = xpcall(fn, function(e) return debug.traceback(tostring(e), 2) end)
    if not ok then
        print(label .. " ERROR " .. flatten(err))
        return false
    end
    return true
end


GameBootstrap = { yieldIfDue = function() end }

local imports = {
    "lib/oop",
    "game/sourceEvents",
    "lib/statemachine",
    "ui/menu",
    "game/eventState",
    "game/fieldBattle",
    "game/sourceText",
    "game/eventText",
    "data/pokemon",
    "data/items",
    "domain/party",
    "domain/storage",
    "domain/inventory",
    "domain/items",
    "domain/worldMotion",
    "domain/itemStorage",
    "domain/coinWallet",
    "domain/safariGame",
    "domain/fieldTravel",
    "domain/decimalInteger",
    "lib/rng",
    "data/individualData",
    "domain/individualStats",
    "battle/dsl",
    "battle/moves",
    "domain/pokemonCodec",
    "game/daycare",
    "domain/npcTrades",
    "domain/gameSession",
    "world/sourceMaps",
    "world/sourceActors",
    "data/ceruleanContent",
    "game/shippedDataPolicy",
    "game/kantoWorld",
    "game/kantoScenes",
}
for _, name in ipairs(imports) do
    if not step("IMPORT " .. name, function() import(name) end) then
        os.exit(1)
    end
end
print("IMPORT ok")

if not step("CONTENT", function() CeruleanContent.install() end) then os.exit(1) end
if not step("SCENES", function() KantoScenes.install() end) then os.exit(1) end
print("INSTALL ok")
local PROJECT = arg[3] or ROOT
local failures = 0
local function fail(message)
    failures = failures + 1
    print("FAIL " .. message)
end

local HOUSES = {
    {city="PewterCity", house="PewterNidoranHouse", map="PEWTER_NIDORAN_HOUSE", key="kanto_pewter_nidoran_house", objects={1,2,3}},
    {city="PewterCity", house="PewterSpeechHouse", map="PEWTER_SPEECH_HOUSE", key="kanto_pewter_speech_house", objects={1,2}},
    {city="ViridianCity", house="ViridianNicknameHouse", map="VIRIDIAN_NICKNAME_HOUSE", key="kanto_viridian_nickname_house", objects={1,2,3,4}},
    {city="ViridianCity", house="ViridianSchoolHouse", map="VIRIDIAN_SCHOOL_HOUSE", key="kanto_viridian_school_house", objects={1,2}},
    {city="CeruleanCity", house="CeruleanTradeHouse", map="CERULEAN_TRADE_HOUSE", key="kanto_cerulean_trade_house", objects={1}},
}
local PARKED_MAPS = { ["PALLET_TOWN"]=true, ["OAKS_LAB"]=true, ["BLUES_HOUSE"]=true }

local function sameValue(left, right)
    if type(left) ~= type(right) then return false end
    if type(left) ~= "table" then return left == right end
    for key, value in pairs(left) do
        if not sameValue(value, right[key]) then return false end
    end
    for key in pairs(right) do
        if left[key] == nil then return false end
    end
    return true
end

local function passable(name, x, y)
    return SourceMaps.cell(name, x, y).collision == 0
end

local function objectMap(house)
    local found = {}
    for _, event in ipairs(SourceMaps._runtimePadded(house).events.objects) do
        found[event.id] = event
    end
    return found
end

local function walk(name, originX, originY, goalX, goalY, blocked)
    local entry = SourceMaps.entry(name)
    local function mark(x, y) return x .. "," .. y end
    local queue = {{originX, originY}}
    local head = 1
    local seen = {[mark(originX, originY)] = true}
    local parents = {}
    while head <= #queue do
        local x, y = queue[head][1], queue[head][2]
        head = head + 1
        if x == goalX and y == goalY then
            local steps = 0
            local cursor = mark(x, y)
            while parents[cursor] do
                steps = steps + 1
                cursor = parents[cursor]
            end
            return steps
        end
        for _, delta in ipairs({{1,0},{-1,0},{0,1},{0,-1}}) do
            local nx, ny = x + delta[1], y + delta[2]
            local key = mark(nx, ny)
            if nx >= 0 and ny >= 0 and nx < entry.width and ny < entry.height
                and not seen[key] and not blocked[key] and passable(name, nx, ny) then
                seen[key] = true
                parents[key] = mark(x, y)
                queue[#queue + 1] = {nx, ny}
            end
        end
    end
    return nil
end

local function facingOf(dx, dy)
    if dx == 1 then return "right" end
    if dx == -1 then return "left" end
    if dy == 1 then return "down" end
    return "up"
end

local function parkedIds()
    local path = PROJECT .. "/Source/data/zRemainder/events.json"
    local events = json.decode(readAll(path))
    local ids = {}
    for _, bucket in ipairs({"events", "signs"}) do
        for id in pairs(events[bucket]) do
            local map = id:match("^pokered:([^:]+):")
            if PARKED_MAPS[map] then ids[#ids + 1] = id end
        end
    end
    local trainers = json.decode(readAll(PROJECT .. "/Source/data/zRemainder/trainers.json")).trainers
    for id in pairs(trainers) do
        local map = id:match("^pokered:([^:]+):")
        if PARKED_MAPS[map] then ids[#ids + 1] = id end
    end
    table.sort(ids)
    return ids
end

local function talkAll()
    PCTerminals = { tryInteract = function() return false end }
    cries = {}
    KantoAudio = {
        playCry = function(species) cries[#cries + 1] = species end,
        receiptCue = function() return nil end,
    }
    local function accept(value) return value end
    local session = GameSession.newSession({
        validateWorld = accept,
        resolveLocation = accept,
        itemDefinitions = ItemData.definitions,
    }, {
        world = {schema = 1, zones = {}, zone_count = 0},
        location = {zone_id = "pokered:PALLET_TOWN", x = 0, y = 0, facing = "down"},
        seed = 1,
    })
    assert(session:activateRNG())
    local recruited, why = session:recruit(Pokemon("squirtle", 5))
    if not recruited then error(why) end
    local ready, problem = session:setIntro({stage = "done", starter = "squirtle", rivalStarter = "bulbasaur"})
    if not ready then error(problem) end
    local machine = StateMachine()
    local player = { gridX = 0, gridY = 0, facing = "up", isMoving = false }
    function player:getFacingTile()
        if self.facing == "up" then return self.gridX, self.gridY - 1 end
        if self.facing == "down" then return self.gridX, self.gridY + 1 end
        if self.facing == "left" then return self.gridX - 1, self.gridY end
        if self.facing == "right" then return self.gridX + 1, self.gridY end
    end
    function player:updateSprite() end
    local actor = { gridX = 0, gridY = 0, def = {}, faceTowards = function() end }
    local npcManager = {
        npcs = { actor },
        motion = {
            requestInteraction = function() return false end,
            finishInteraction = function() end,
            actor = function() return nil end,
        },
    }
    function npcManager:getNPCAt(x, y)
        if actor.gridX == x and actor.gridY == y then return actor end
    end
    local game = { session = session, player = player, npcManager = npcManager, machine = machine }
    local event = EventState(game)
    local dialog = State("dialog")
    function dialog:enter(lines, callback)
        self.lines = lines
        self.callback = callback
    end
    local overworld = State("overworld")
    overworld.sub = StateMachine()
    overworld.sub:register("explore", State("explore"))
    overworld.sub:change("explore")
    machine:register("overworld", overworld)
    machine:register("event", event)
    machine:register("dialog", dialog)
    machine:change("overworld")

    local talked = 0
    for _, house in ipairs(HOUSES) do
        local door
        for _, warp in ipairs(SourceMaps.descriptor(house.city).warps) do
            if warp.destination and warp.destination.map == house.map then door = warp break end
        end
        if not door then fail("city door missing " .. house.map) else
            local spec = SourceMaps.warpSpec(house.city, door)
            print(string.format("DOOR %s id=%s status=%s to=%s x=%s y=%s",
                house.map, door.id, tostring(spec.status), tostring(spec.to), tostring(spec.toX), tostring(spec.toY)))
            if spec.status ~= "bound" or spec.to ~= house.key then
                fail("door " .. house.map .. " did not bind " .. house.key)
            end
            local found = objectMap(house.house)
            local blocked = {}
            for _, eventObject in pairs(found) do blocked[eventObject.x .. "," .. eventObject.y] = true end
            local entry = SourceMaps.entry(house.house)
            currentZone = {
                stableID = "pokered:" .. house.map,
                width = entry.width, height = entry.height,
                isSliceReady = function() return false end,
            }
            for _, index in ipairs(house.objects) do
                local id = "pokered:" .. house.map .. ":objects:" .. index
                local eventObject = found[id]
                if not eventObject then
                    fail("runtime object missing " .. id)
                else
                    local stand
                    for _, delta in ipairs({{1,0},{-1,0},{0,1},{0,-1}}) do
                        local sx, sy = eventObject.x + delta[1], eventObject.y + delta[2]
                        if sx >= 0 and sy >= 0 and sx < entry.width and sy < entry.height
                            and not blocked[sx .. "," .. sy] and passable(house.house, sx, sy) then
                            local steps = walk(house.house, spec.toX, spec.toY, sx, sy, blocked)
                            if steps then stand = {sx, sy, steps, delta[1], delta[2]} break end
                        end
                    end
                    if not stand then
                        fail("no walk from the door to " .. id)
                        print(string.format("TALK %s steps= door=%s text= cry= gaps=0 block=no-walk", id, spec.to))
                    else
                        player.gridX, player.gridY = stand[1], stand[2]
                        player.facing = facingOf(-stand[4], -stand[5])
                        player.isMoving = false
                        player.pendingEdgeDoor = nil
                        player.lastTraversalBlock = nil
                        actor.gridX, actor.gridY = eventObject.x, eventObject.y
                        actor.def.source_event_id = id
                        cries = {}
                        dialog.lines, dialog.callback = nil, nil
                        event.audioGaps = nil
                        local pressed = KantoWorld.tryInteract(game)
                        local text = ""
                        if dialog.callback then
                            local callback = dialog.callback
                            local lines = dialog.lines or {}
                            dialog.callback = nil
                            machine:pop()
                            callback()
                            local parts = {}
                            for _, line in ipairs(lines) do parts[#parts + 1] = tostring(line.text) end
                            text = table.concat(parts, " | ")
                        end
                        local block = player.lastTraversalBlock
                        local gapCount = event.audioGaps and #event.audioGaps or 0
                        print(string.format("TALK %s steps=%d door=%s pressed=%s text=%s cry=%s gaps=%d block=%s",
                            id, stand[3], tostring(spec.to), tostring(pressed), text:gsub("\n", " "),
                            table.concat(cries, ","), gapCount,
                            block and (tostring(block.kind) .. ":" .. tostring(block.id)) or ""))
                        talked = talked + 1
                        if machine:getCurrent() ~= "overworld" then
                            fail("event stack left " .. id .. " on " .. tostring(machine:getCurrent()))
                            machine:change("overworld")
                        end
                    end
                end
            end
        end
    end
    print("TALK count=" .. talked)
end

local function renderAll()
    local ids = {}
    for _, house in ipairs(HOUSES) do
        for _, index in ipairs(house.objects) do
            ids[#ids + 1] = "pokered:" .. house.map .. ":objects:" .. index
        end
    end
    table.sort(ids)
    local rendered, pages = 0, 0
    for _, id in ipairs(ids) do
        if not SourceEvents.has(id) then
            fail(id .. " unregistered")
        else
            local ok, err = xpcall(function()
                local descriptor = SourceEvents.descriptor(id)
                local labels = {}
                for _, stepRow in ipairs(descriptor.steps) do
                    if stepRow.op == "dialog" then
                        for _, label in ipairs(stepRow.labels) do labels[#labels + 1] = label end
                    end
                end
                local result = SourceEvents.pages(id, labels, {})
                assert(type(result) == "table" and #result > 0, "no pages")
                for _, page in ipairs(result) do
                    assert(type(page.text) == "string" and page.text ~= "", "empty page")
                    pages = pages + 1
                end
                local shown = {}
                for _, page in ipairs(result) do
                    shown[#shown + 1] = page.text:gsub("\n", " | ")
                end
                print("PAGE " .. id .. " " .. table.concat(shown, " || "))
                rendered = rendered + 1
            end, function(e) return debug.traceback(tostring(e), 2) end)
            if not ok then fail(id .. " " .. tostring(err):gsub("%s+", " ")) end
        end
    end
    print(string.format("RENDER events=%d pages=%d", rendered, pages))
end

local EXCLUDED_IDS = {
    ["pokered:OAKS_LAB:objects:1"] = true,
    ["pokered:OAKS_LAB:objects:8"] = true,
    ["pokered:BLUES_HOUSE:objects:2"] = true,
}
local function parkedAll()
    local ids = parkedIds()
    print("PARKED count=" .. #ids)
    for _, id in ipairs(ids) do
        local registered = SourceEvents.has(id)
        print("KEPT " .. id .. " registered=" .. tostring(registered))
        if EXCLUDED_IDS[id] then
            if registered then fail("parked id registered " .. id) end
        elseif not registered then
            fail("pallet id unregistered " .. id)
        end
    end
    local trade = "pokered:CERULEAN_TRADE_HOUSE:objects:2"
    print("KEPT " .. trade .. " registered=" .. tostring(SourceEvents.has(trade)))
    if SourceEvents.has(trade) then fail("trade object registered") end
end

local function spritesAll()
    local shipped = json.decode(readAll(SOURCE .. "data/zRemainder/sprites.json")).sprites
    local names = {}
    for name in pairs(shipped) do names[#names + 1] = name end
    table.sort(names)
    local field
    local ok, err = pcall(function()
        field = SourceEvents._contentField("data/zRemainder/", "sprites", "sprites")
    end)
    if not ok then
        fail("sprite cache field " .. tostring(err):gsub("%s+", " "))
        print("SPRITES count=0")
        return
    end
    local catalog = json.decode(readAll(SOURCE .. "data/contentCache/catalog.json"))
    local matched = 0
    for _, name in ipairs(names) do
        local digest = field[name]
        if not digest then
            fail("cache missing sprite " .. name)
        else
            local cached = SourceEvents._contentRecord(digest)
            local played = CeruleanContent.sprite(name)
            local again = CeruleanContent.sprite(name)
            if not sameValue(cached, shipped[name]) then fail("cache bytes differ " .. name) end
            if not sameValue(played, cached) or not sameValue(again, played) then
                fail("play resolved a different sprite " .. name)
            else
                local others = 0
                for root, package in pairs(catalog.packages) do
                    if root ~= "data/zRemainder/" then
                        local other = SourceEvents._contentField(root, "sprites", "sprites")[name]
                        if other then
                            others = others + 1
                            if other ~= digest then fail("package digest differs " .. root .. " " .. name) end
                        end
                    end
                end
                matched = matched + 1
                print(string.format("SPRITE %s digest=%s others=%d", name, digest, others))
            end
        end
    end
    print("SPRITES count=" .. matched)
end

local function overlapAll()
    local excludedMaps = {
        POWER_PLANT = true,
        CERULEAN_CAVE_1F = true,
        CERULEAN_CAVE_2F = true,
        CERULEAN_CAVE_B1F = true,
    }
    local function mapOf(id)
        return id:match("^pokered:([^:]+):")
    end
    local excluded = {}
    local events = json.decode(readAll(PROJECT .. "/Source/data/zRemainder/events.json"))
    for _, bucket in ipairs({"events", "signs"}) do
        for id in pairs(events[bucket] or {}) do
            if excludedMaps[mapOf(id)] then excluded[#excluded + 1] = id end
        end
    end
    local trainers = json.decode(readAll(PROJECT .. "/Source/data/zRemainder/trainers.json")).trainers
    for id in pairs(trainers) do
        if excludedMaps[mapOf(id)] then excluded[#excluded + 1] = id end
    end
    local plant = json.decode(readAll(PROJECT .. "/Source/data/endgame/powerPlant.json"))
    local plantIds = {}
    for _, row in ipairs(plant.statics) do plantIds[#plantIds + 1] = row.id end
    for _, row in ipairs(plant.items) do plantIds[#plantIds + 1] = row.id end
    local houses = {}
    for _, house in ipairs(HOUSES) do
        for _, index in ipairs(house.objects) do
            houses[#houses + 1] = "pokered:" .. house.map .. ":objects:" .. index
        end
    end
    if not step("ENDGAME", function()
        import "game/endgameStory"
        EndgameStory.install()
    end) then
        os.exit(1)
    end
    local overlap = 0
    local excludedRegistered = 0
    for _, id in ipairs(houses) do
        local remainder = SourceEvents.has(id, "zRemainder")
        local ownedByPlant = SourceEvents.has(id, "endgame")
        if remainder and ownedByPlant then overlap = overlap + 1 end
        if not remainder or ownedByPlant then fail("house owner " .. id) end
        print("HOUSE " .. id .. " content=zRemainder")
    end
    for _, id in ipairs(plantIds) do
        local remainder = SourceEvents.has(id, "zRemainder")
        local ownedByPlant = SourceEvents.has(id, "endgame")
        if remainder then overlap = overlap + 1 end
        if not ownedByPlant or remainder then fail("plant owner " .. id) end
        print("PLANT " .. id .. " content=endgame")
    end
    for _, id in ipairs(excluded) do
        if SourceEvents.has(id, "zRemainder") then
            excludedRegistered = excludedRegistered + 1
            overlap = overlap + 1
            fail("excluded registered " .. id)
        end
    end
    print("OVERLAP count=" .. overlap)
    print("EXCLUDED registered=" .. excludedRegistered)
    print("PLANT count=" .. #plantIds)
    print("HOUSE count=" .. #houses)
end

if COMMAND == "overlap" then
    overlapAll()
    print("FAILURES " .. failures)
    os.exit(failures == 0 and 0 or 1)
end

if COMMAND == "play" then
    local ok, err = xpcall(talkAll, function(e) return debug.traceback(tostring(e), 2) end)
    if not ok then fail("talk " .. tostring(err):gsub("%s+", " ")) end
    renderAll()
    local parkedOk, parkedErr = xpcall(parkedAll, function(e) return debug.traceback(tostring(e), 2) end)
    if not parkedOk then fail("parked " .. tostring(parkedErr):gsub("%s+", " ")) end
    spritesAll()
    print("FAILURES " .. failures)
    os.exit(failures == 0 and 0 or 1)
end
error("unknown command " .. tostring(COMMAND))
"""

_PLAY = {}


def parked_ids():
    events = json.loads((ROOT / "Source/data/zRemainder/events.json").read_text())
    trainers = json.loads((ROOT / "Source/data/zRemainder/trainers.json").read_text())["trainers"]
    found = []
    for bucket in ("events", "signs"):
        for event_id in events[bucket]:
            if ":".join(event_id.split(":")[:2]) in PARKED_MAPS:
                found.append(event_id)
    for trainer_id in trainers:
        if ":".join(trainer_id.split(":")[:2]) in PARKED_MAPS:
            found.append(trainer_id)
    return sorted(found)


def early_labels():
    events = json.loads((ROOT / "Source/data/zRemainder/events.json").read_text())["events"]
    labels = []
    for event_id, descriptor in events.items():
        if ":".join(event_id.split(":")[:2]) in HOUSES:
            for step in descriptor["steps"]:
                if step["op"] == "dialog":
                    labels.extend(step["labels"])
    return labels


def _lua(root, command, project):
    HOST_PATH.write_text(HOST)
    completed = subprocess.run(
        [host_env.lua_binary(), str(HOST_PATH), str(root), command, str(project)],
        check=False, capture_output=True, text=True,
    )
    return completed.returncode, completed.stdout + completed.stderr


def _line(output, prefix):
    return next(line for line in output.splitlines() if line.startswith(prefix))


class EarlyHouseNpcTests(unittest.TestCase):
    def play(self):
        if "output" not in _PLAY:
            code, output = _lua(ROOT, "play", ROOT)
            _PLAY["code"] = code
            _PLAY["output"] = output
        return _PLAY["code"], _PLAY["output"]

    def test_city_door_dispatch_shows_each_text_and_both_cries(self):
        code, output = self.play()
        self.assertEqual(len(TALKS), 12)
        for event_id, fragment, cry in TALKS:
            house = ":".join(event_id.split(":")[:2])
            door = _line(output, "DOOR " + house.split(":", 1)[1])
            self.assertIn("status=bound", door, output)
            self.assertIn("to=" + DOORS[house], door, output)
            talk = _line(output, "TALK " + event_id + " ")
            self.assertRegex(talk, r"steps=\d+")
            self.assertIn("door=" + DOORS[house], talk, output)
            self.assertIn("pressed=true", talk, output)
            self.assertIn("block=", talk)
            self.assertNotIn("unimplemented-source-event", talk, output)
            self.assertIn(fragment, talk, output)
            if cry:
                self.assertIn("cry=" + cry, talk, output)
                self.assertIn("gaps=1", talk, output)
            else:
                self.assertIn("cry= gaps=", talk, output)
                self.assertIn("gaps=0", talk, output)
        self.assertIn("TALK count=12", output)
        self.assertEqual(code, 0, output)

    def test_pages_render_twelve_events_and_parked_ids_stay_out(self):
        dialogue = json.loads((ROOT / "Source/data/zRemainder/dialogue.json").read_text())["texts"]
        labels = early_labels()
        self.assertEqual(len(labels), 12)
        for label in labels:
            ops = [row["op"] for row in dialogue[label]["recipe"]]
            self.assertNotIn("text_ram", ops, label)
        code, output = self.play()
        render = _line(output, "RENDER ")
        self.assertEqual(render, "RENDER events=12 pages=" + render.split("pages=", 1)[1], output)
        self.assertTrue(render.startswith("RENDER events=12 pages="), output)
        pages = [line for line in output.splitlines() if line.startswith("PAGE ")]
        self.assertEqual(len(pages), 12, output)
        for event_id, fragment, _cry in TALKS:
            page = _line(output, "PAGE " + event_id + " ")
            self.assertIn(fragment, page, output)
            self.assertNotEqual(page.split(" ", 2)[-1].strip(), "")
        parked = parked_ids()
        excluded = (
            "pokered:OAKS_LAB:objects:1",
            "pokered:OAKS_LAB:objects:8",
            "pokered:BLUES_HOUSE:objects:2",
        )
        registered = (
            "pokered:PALLET_TOWN:objects:2",
            "pokered:PALLET_TOWN:objects:3",
            "pokered:PALLET_TOWN:background_events:1",
            "pokered:PALLET_TOWN:background_events:2",
            "pokered:PALLET_TOWN:background_events:3",
            "pokered:PALLET_TOWN:background_events:4",
            "pokered:OAKS_LAB:objects:6",
            "pokered:OAKS_LAB:objects:7",
            "pokered:OAKS_LAB:objects:9",
            "pokered:OAKS_LAB:objects:10",
            "pokered:OAKS_LAB:objects:11",
            "pokered:BLUES_HOUSE:objects:3",
        )
        self.assertEqual(set(parked), set(excluded) | set(registered))
        for event_id in excluded:
            self.assertIn("KEPT " + event_id + " registered=false", output)
        for event_id in registered:
            self.assertIn("KEPT " + event_id + " registered=true", output)
        self.assertIn("KEPT pokered:CERULEAN_TRADE_HOUSE:objects:2 registered=false", output)
        self.assertEqual(code, 0, output)

    def test_power_plant_and_caves_stay_out_of_zremainder(self):
        excluded_maps = {
            "pokered:CERULEAN_CAVE_1F",
            "pokered:CERULEAN_CAVE_2F",
            "pokered:CERULEAN_CAVE_B1F",
            "pokered:POWER_PLANT",
        }
        pins = json.loads((ROOT / "tools/references/content-cache.json").read_text())
        pinned = pins["package_exclusions"]["data/zRemainder/"]["maps"]
        for map_id in excluded_maps:
            self.assertIn(map_id, pinned)
        catalog = json.loads((ROOT / "Source/data/contentCache/catalog.json").read_text())
        package = catalog["packages"]["data/zRemainder/"]
        cache = ROOT / "Source/data/contentCache"
        remainder_ids = set()
        for field in ("events", "signs"):
            records = json.loads((cache / f"{package}-events-{field}.json").read_text())["records"]
            remainder_ids.update(records)
            for event_id in records:
                self.assertNotIn(":".join(event_id.split(":")[:2]), excluded_maps, event_id)
        trainers = json.loads((cache / f"{package}-trainers-trainers.json").read_text())["records"]
        for trainer_id in trainers:
            self.assertNotIn(":".join(trainer_id.split(":")[:2]), excluded_maps, trainer_id)
        plant = json.loads((ROOT / "Source/data/endgame/powerPlant.json").read_text())
        plant_ids = [row["id"] for row in plant["statics"]] + [row["id"] for row in plant["items"]]
        self.assertGreater(len(plant_ids), 0)
        self.assertTrue(set(plant_ids).isdisjoint(remainder_ids))
        code, output = _lua(ROOT, "overlap", ROOT)
        self.assertIn("OVERLAP count=0", output, output)
        self.assertIn("EXCLUDED registered=0", output, output)
        self.assertIn("HOUSE count=12", output, output)
        self.assertIn("PLANT count=" + str(len(plant_ids)), output, output)
        for event_id, _fragment, _cry in TALKS:
            self.assertIn("HOUSE " + event_id + " content=zRemainder", output, output)
        for event_id in plant_ids:
            self.assertIn("PLANT " + event_id + " content=endgame", output, output)
            self.assertNotIn("excluded registered " + event_id, output)
        self.assertEqual(code, 0, output)

    def test_sprites_match_the_cache_every_other_copy_and_play(self):
        shipped_path = ROOT / "Source/data/zRemainder/sprites.json"
        shipped = json.loads(shipped_path.read_text())["sprites"]
        self.assertEqual(len(shipped), 22)
        catalog = json.loads((ROOT / "Source/data/contentCache/catalog.json").read_text())
        self.assertIn("data/zRemainder/", catalog["packages"])
        package = catalog["packages"]["data/zRemainder/"]
        cache = ROOT / "Source/data/contentCache"
        index = json.loads((cache / f"{package}-sprites-sprites.json").read_text())["records"]
        self.assertEqual(set(index), set(shipped))
        seen = {}
        for name, strip in shipped.items():
            digest = index[name]
            chunk = json.loads((cache / "chunks-v2" / digest[:2] / f"{digest}.json").read_text())
            self.assertEqual(chunk, strip, name)
            seen[name] = digest
        for root, other_name in catalog["packages"].items():
            if root == "data/zRemainder/":
                continue
            other = json.loads((cache / f"{other_name}-sprites-sprites.json").read_text())["records"]
            for name, digest in other.items():
                if name in seen:
                    self.assertEqual(digest, seen[name], (root, name))
        for path in (ROOT / "Source").rglob("sprites.json"):
            if path.resolve() == shipped_path.resolve():
                continue
            other = json.loads(path.read_text()).get("sprites", {})
            for name, strip in other.items():
                if name in shipped:
                    self.assertEqual(strip, shipped[name], (str(path), name))
        code, output = self.play()
        sprite_lines = [line for line in output.splitlines() if line.startswith("SPRITE ")]
        self.assertEqual(len(sprite_lines), 22, output)
        self.assertIn("SPRITES count=22", output)
        self.assertEqual(code, 0, output)

    def test_staged_production_omits_event_sidecars_and_resolves_text(self):
        stage = Path(tempfile.mkdtemp(prefix="m2-a0-early-npcs-", dir="/var/tmp"))
        self.addCleanup(shutil.rmtree, stage, True)
        from tools.build import stage_production
        stage_production(ROOT, stage)
        source = stage / "Source"
        self.assertFalse((source / "data/zRemainder/events.json").exists())
        self.assertFalse((source / "data/zRemainder/dialogue.json").exists())
        self.assertFalse((source / "data/zRemainder/trainers.json").exists())
        self.assertTrue((source / "data/zRemainder/sprites.json").is_file())
        self.assertFalse((source / "dev").exists())
        code, output = _lua(stage, "play", ROOT)
        self.assertIn("RENDER events=12", output, output)
        self.assertIn("TALK count=12", output, output)
        for event_id, fragment, cry in TALKS:
            talk = _line(output, "TALK " + event_id + " ")
            self.assertIn(fragment, talk, output)
            self.assertNotIn("unimplemented-source-event", talk, output)
            if cry:
                self.assertIn("cry=" + cry, talk, output)
        self.assertEqual(code, 0, output)


if __name__ == "__main__":
    unittest.main()
