#!/usr/bin/env python3
"""Imported Pallet maps: registration, visibility, parcel, rival, and sprites."""
from tools.tests import _env as host_env

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST_PATH = Path("/var/tmp/m1-pallet-maps-a-host.lua")
TIP = "fee0c9062618d6567e57e6431cd6e3a793c9a058"
EXCLUDED = (
    "pokered:OAKS_LAB:objects:1",
    "pokered:OAKS_LAB:objects:8",
    "pokered:BLUES_HOUSE:objects:2",
)
REGISTERED = (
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
OAK1 = "pokered:OAKS_LAB:objects:5"
KEPT_MAPS = (
    "pokered:CERULEAN_CAVE_1F",
    "pokered:CERULEAN_CAVE_2F",
    "pokered:CERULEAN_CAVE_B1F",
    "pokered:POWER_PLANT",
    "pokered:COLOSSEUM",
    "pokered:TRADE_CENTER",
)
ZONES = ("pokered:OAKS_LAB", "oaks_lab", "pokered:PALLET_TOWN", "pallet_town")
STAGES = ("pre_oak", "choose", "pre_rival", "done")
BALLS = {
    "pokered:OAKS_LAB:objects:2": "charmander",
    "pokered:OAKS_LAB:objects:3": "squirtle",
    "pokered:OAKS_LAB:objects:4": "bulbasaur",
}
ACTORS = (
    "pokered:PALLET_TOWN:objects:1",
    OAK1,
    "pokered:OAKS_LAB:objects:8",
    "pokered:OAKS_LAB:objects:1",
    *BALLS,
    "pokered:OAKS_LAB:objects:6",
    "pokered:OAKS_LAB:objects:7",
    "pokered:BLUES_HOUSE:objects:1",
    "pokered:BLUES_HOUSE:objects:2",
    "pokered:BLUES_HOUSE:objects:3",
    "authored:oaks_lab:npc:2",
    "authored:oaks_lab:npc:9",
)

HOST = r"""local ROOT = assert(arg[1], "root required")
local COMMAND = assert(arg[2], "command required")
local SOURCE = ROOT .. "/Source/"
TILE_SIZE = 32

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
    local count, array = 0, true
    for key in pairs(value) do
        count = count + 1
        if type(key) ~= "number" or key < 1 or key ~= math.floor(key) then array = false end
    end
    if array and count > 0 and count == #value then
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

local imageSerial = 0
local function newImage()
    imageSerial = imageSerial + 1
    local image = { id = imageSerial }
    function image:setMaskImage() end
    function image:getSize() return 32, 32 end
    function image:draw() end
    function image:copy() return newImage() end
    return image
end

local sprites = {}
local Sprite = {}
Sprite.__index = Sprite
function Sprite:init() end
function Sprite:setImage(image) self.image = image end
function Sprite:setCenter() end
function Sprite:moveTo(x, y) self.x, self.y = x, y end
function Sprite:setZIndex(z) self.z = z end
function Sprite:setUpdatesEnabled(flag) self.updates = flag end
function Sprite:add() sprites[#sprites + 1] = self end
function Sprite:remove() end

function class(name)
    local cls = {}
    cls.__index = cls
    function cls:init() end
    local function construct(...)
        local obj = setmetatable({}, cls)
        obj:init(...)
        return obj
    end
    function cls.extends(parent)
        cls.super = parent
        setmetatable(cls, {__index = parent, __call = function(_, ...) return construct(...) end})
        _G[name] = cls
        return cls
    end
    setmetatable(cls, {__call = function(_, ...) return construct(...) end})
    _G[name] = cls
    return cls
end

playdate = {
    kButtonA = 1,
    buttonJustPressed = function() return false end,
    buttonIsPressed = function() return false end,
    getCrankChange = function() return 0 end,
    isCrankDocked = function() return true end,
    getCurrentTimeMilliseconds = function() return 0 end,
    getSecondsSinceEpoch = function() return 0 end,
    graphics = {
        kColorWhite = 1, kColorBlack = 0, kColorClear = 2, kImageFlippedX = 1,
        image = { new = function() return newImage() end },
        sprite = Sprite,
        pushContext = function() end, popContext = function() end,
        setColor = function() end, fillRect = function() end, setPattern = function() end,
        setDrawOffset = function() end,
    },
    display = { setOffset = function() end, setRefreshRate = function() end },
    datastore = { read = function() return nil end, write = function() return true end },
    file = { kFileRead = 3, kFileWrite = 2, kFileAppend = 4 },
}
gfx = playdate.graphics
function gfx.sprite.new(image)
    local sprite = setmetatable({ image = image }, Sprite)
    return sprite
end
function gfx.sprite.getAllSprites() return sprites end
function gfx.sprite.update() end
function gfx.sprite.addDirtyRect() end
function gfx.sprite.removeAll() sprites = {} end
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

local loaded = {}
local function loadPlaydate(path)
    local source = readAll(path)
    source = source:gsub("([%w_%.]+)%s*([%+%-])=%s*", "%1 = %1 %2 ")
    return assert(load(source, "@" .. path))
end
function import(name)
    if loaded[name] then return end
    loaded[name] = true
    local ok, problem = pcall(loadPlaydate, SOURCE .. name .. ".lua")
    if not ok then loaded[name] = nil; error(problem) end
    ok, problem = pcall(problem)
    if not ok then loaded[name] = nil; error(problem) end
end

local failures = 0
local function flatten(err) return tostring(err):gsub("%s+", " ") end
local function fail(message)
    failures = failures + 1
    print("FAIL " .. message)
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

local function finish(marker)
    print("FAILURES " .. failures)
    if failures == 0 then print(marker) end
    os.exit(failures == 0 and 0 or 1)
end

if COMMAND == "maps" then
    local names = {
        "lib/oop", "lib/shade", "world/tilefactory", "world/spritefactory",
        "game/sourceEvents", "lib/statemachine", "ui/menu", "game/eventState",
        "game/fieldBattle", "game/sourceText", "game/eventText", "data/pokemon",
        "data/items", "domain/party", "domain/storage", "domain/inventory",
        "domain/items", "domain/worldMotion", "domain/itemStorage", "domain/coinWallet",
        "domain/safariGame", "domain/fieldTravel", "domain/decimalInteger", "lib/rng",
        "data/individualData", "domain/individualStats", "battle/dsl", "battle/moves",
        "domain/pokemonCodec", "game/daycare", "domain/npcTrades", "domain/gameSession",
        "world/sourceMaps", "world/sourceActors", "data/ceruleanContent",
        "game/shippedDataPolicy", "game/kantoWorld", "game/kantoScenes",
        "game/endgameStory", "game/fieldItems", "world/npc",
    }
    for _, name in ipairs(names) do
        if not step("IMPORT " .. name, function() import(name) end) then os.exit(1) end
    end
    if not step("SPRITES", function() SpriteFactory.initialize() end) then os.exit(1) end
    if not step("ART", function() EndgameStory.prepareArt() end) then os.exit(1) end
    if not step("CONTENT", function() CeruleanContent.install() end) then os.exit(1) end
    if not step("SCENES", function() KantoScenes.install() end) then os.exit(1) end
    PCTerminals = { tryInteract = function() return false end }
    EventArt = {
        pokedex = function() return { name = "pokedex" } end,
        walking = function()
            return { down = { name = "down" }, up = { name = "up" }, left = { name = "left" }, right = { name = "right" } }
        end,
    }

    local watched = {
        "pokered:OAKS_LAB:objects:1", "pokered:OAKS_LAB:objects:8", "pokered:BLUES_HOUSE:objects:2",
        "pokered:OAKS_LAB:objects:5",
        "pokered:PALLET_TOWN:objects:2", "pokered:PALLET_TOWN:objects:3",
        "pokered:PALLET_TOWN:background_events:1", "pokered:PALLET_TOWN:background_events:2",
        "pokered:PALLET_TOWN:background_events:3", "pokered:PALLET_TOWN:background_events:4",
        "pokered:OAKS_LAB:objects:6", "pokered:OAKS_LAB:objects:7", "pokered:OAKS_LAB:objects:9",
        "pokered:OAKS_LAB:objects:10", "pokered:OAKS_LAB:objects:11", "pokered:BLUES_HOUSE:objects:3",
    }
    for _, id in ipairs(watched) do
        print("HAS " .. id .. " " .. tostring(SourceEvents.has(id)))
    end
    local seen = {}
    for _, id in ipairs(watched) do
        if seen[id] then fail("duplicate watch " .. id) end
        seen[id] = true
    end

    local function pagesOf(id)
        local descriptor = SourceEvents.descriptor(id)
        local labels = {}
        for _, stepRow in ipairs(descriptor.steps or {}) do
            if stepRow.op == "dialog" then
                for _, label in ipairs(stepRow.labels) do labels[#labels + 1] = label end
            end
        end
        local result = SourceEvents.pages(id, labels, {})
        assert(#result > 0, "no pages")
        local text = {}
        for _, page in ipairs(result) do
            assert(type(page.text) == "string" and page.text ~= "", "empty page")
            text[#text + 1] = page.text:gsub("\n", " ")
        end
        return table.concat(text, " | ")
    end
    for _, id in ipairs(watched) do
        if SourceEvents.has(id) then
            local ok, err = xpcall(function()
                print("PAGE " .. id .. " " .. pagesOf(id))
            end, function(e) return debug.traceback(tostring(e), 2) end)
            if not ok then fail("page " .. id .. " " .. flatten(err)) end
        end
    end

    local counter = { bulbasaur = "charmander", charmander = "squirtle", squirtle = "bulbasaur" }
    local function accept(value) return value end
    local function sessionAt(stage)
        local session = GameSession.newSession({
            validateWorld = accept, resolveLocation = accept, itemDefinitions = ItemData.definitions,
        }, {
            world = { schema = 1, zones = {}, zone_count = 0 },
            location = { zone_id = "pokered:PALLET_TOWN", x = 5, y = 5, facing = "up" },
            seed = 1,
        })
        assert(session:activateRNG())
        local intro = { stage = stage }
        if stage ~= "pre_oak" and stage ~= "lab_greet" and stage ~= "choose" then
            intro.starter = "charmander"
            intro.rivalStarter = counter.charmander
            if stage == "done" or stage == "goodbye" then intro.rivalOutcome = true end
        end
        local ready, problem = session:setIntro(intro)
        assert(ready, problem)
        if intro.starter then
            local recruited, why = session:recruit(Pokemon("charmander", 5))
            assert(recruited, why)
        end
        return session
    end
    local function useZone(id)
        local collision = {}
        for y = 1, 12 do
            collision[y] = {}
            for x = 1, 12 do collision[y][x] = 0 end
        end
        currentZone = {
            stableID = id, width = 12, height = 12, collision = collision,
            isSliceReady = function() return false end,
        }
    end
    local function shown(session, eventId)
        local metadata = KantoScenes.actorMetadata({ name = "probe" }, { id = eventId }, { session = session })
        for _, condition in ipairs(metadata.visibility or {}) do
            assert(condition.group == "quest", "unexpected visibility group")
            local value = session:questFlag(condition.id) == true
            if value ~= condition.equals then return false end
        end
        return true
    end
    local actors = {
        "pokered:PALLET_TOWN:objects:1", "pokered:OAKS_LAB:objects:5", "pokered:OAKS_LAB:objects:8",
        "pokered:OAKS_LAB:objects:1", "pokered:OAKS_LAB:objects:2", "pokered:OAKS_LAB:objects:3",
        "pokered:OAKS_LAB:objects:4", "pokered:OAKS_LAB:objects:6", "pokered:OAKS_LAB:objects:7",
        "pokered:BLUES_HOUSE:objects:1", "pokered:BLUES_HOUSE:objects:2", "pokered:BLUES_HOUSE:objects:3",
        "authored:oaks_lab:npc:2", "authored:oaks_lab:npc:9",
    }
    local zones = { "pokered:OAKS_LAB", "oaks_lab", "pokered:PALLET_TOWN", "pallet_town" }
    local stages = { "pre_oak", "choose", "pre_rival", "done" }
    for _, zone in ipairs(zones) do
        useZone(zone)
        for _, stage in ipairs(stages) do
            local session = sessionAt(stage)
            for _, id in ipairs(actors) do
                print(string.format("SEE %s %s %s %s", zone, stage, id, tostring(shown(session, id))))
            end
        end
    end
    local parcelSession = sessionAt("done")
    assert(parcelSession:setQuestFlag("EVENT_GOT_OAKS_PARCEL", true))
    assert(parcelSession:inventory():add("oaksParcel", 1))
    useZone("pokered:OAKS_LAB")
    print("SEE parcel done pokered:OAKS_LAB:objects:1 " .. tostring(shown(parcelSession, "pokered:OAKS_LAB:objects:1")))
    assert(parcelSession:setQuestFlag("EVENT_GOT_POKEDEX", true))
    print("SEE dex done pokered:OAKS_LAB:objects:6 " .. tostring(shown(parcelSession, "pokered:OAKS_LAB:objects:6")))
    print("SEE dex done pokered:OAKS_LAB:objects:1 " .. tostring(shown(parcelSession, "pokered:OAKS_LAB:objects:1")))
    local townSession = sessionAt("done")
    assert(townSession:setQuestFlag("EVENT_GOT_TOWN_MAP", true))
    print("SEE town done pokered:BLUES_HOUSE:objects:1 " .. tostring(shown(townSession, "pokered:BLUES_HOUSE:objects:1")))
    print("SEE town done pokered:BLUES_HOUSE:objects:2 " .. tostring(shown(townSession, "pokered:BLUES_HOUSE:objects:2")))
    print("SEE town done pokered:BLUES_HOUSE:objects:3 " .. tostring(shown(townSession, "pokered:BLUES_HOUSE:objects:3")))

    local function zeros()
        local collision = {}
        for y = 1, 12 do
            collision[y] = {}
            for x = 1, 12 do collision[y][x] = 0 end
        end
        return collision
    end
    local function drain(game, dialog)
        local event = game.machine:get("event")
        for _ = 1, 500 do
            local root = game.machine:getCurrent()
            if root == "overworld" then return true, event end
            if root == "dialog" then
                local callback = dialog.callback
                dialog.callback = nil
                game.machine:pop()
                if callback then callback() end
            elseif root == "event" then
                event:update()
            else
                error("unexpected overlay " .. tostring(root))
            end
        end
        return false, event
    end
    local function playSession(zone, actorId, actorName, spriteKey, gridX, gridY)
        local session = sessionAt("done")
        useZone(zone)
        currentZone.collision = zeros()
        local machine = StateMachine()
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
        machine:register("dialog", dialog)
        local player = { gridX = gridX, gridY = gridY + 1, facing = "up", isMoving = false }
        function player:getFacingTile() return self.gridX, self.gridY - 1 end
        function player:updateSprite() end
        local actor = NPC(gridX, gridY, actorName, {}, nil, spriteKey, "down")
        actor.def = { source_event_id = actorId }
        local npcs = { actor }
        local npcManager = { npcs = npcs, motion = {
            requestInteraction = function() return false end,
            finishInteraction = function() end,
            actor = function() return nil end,
        } }
        function npcManager:getNPCAt(x, y)
            for _, item in ipairs(self.npcs) do
                if item.gridX == x and item.gridY == y then return item end
            end
        end
        function npcManager:findByName(name)
            for _, item in ipairs(self.npcs) do
                if item.name == name then return item end
            end
        end
        function npcManager:addNPC(item) self.npcs[#self.npcs + 1] = item end
        function npcManager:removeNPC(item)
            local kept = {}
            for _, other in ipairs(self.npcs) do
                if other ~= item then kept[#kept + 1] = other end
            end
            self.npcs = kept
        end
        local game = { session = session, player = player, npcManager = npcManager, machine = machine }
        machine:register("event", EventState(game))
        machine:change("overworld")
        return game, dialog, session
    end
    local function handParcel(zone, actorId)
        local game, dialog, session = playSession(zone, actorId, "OAK", "oak", 5, 2)
        assert(session:setQuestFlag("EVENT_GOT_OAKS_PARCEL", true))
        assert(session:inventory():add("oaksParcel", 1))
        local pressed = KantoWorld.tryInteract(game)
        local settled, event = drain(game, dialog)
        local second = KantoWorld.tryInteract(game)
        local settledAgain = drain(game, dialog)
        local line = string.format(
            "PARCEL zone=%s id=%s pressed=%s settled=%s qty=%s dex=%s parcel=%s again=%s settledAgain=%s qty2=%s phase=%s waiting=%s",
            zone, actorId, tostring(pressed), tostring(settled),
            tostring(session:inventory():quantity("oaksParcel")),
            tostring(session:questFlag("EVENT_GOT_POKEDEX")),
            tostring(session:questFlag("EVENT_OAK_GOT_PARCEL")),
            tostring(second), tostring(settledAgain),
            tostring(session:inventory():quantity("oaksParcel")),
            tostring(event and event.phase), tostring(event and event.waiting))
        local good = pressed and settled and settledAgain and second
            and session:inventory():quantity("oaksParcel") == 0
            and session:questFlag("EVENT_GOT_POKEDEX") == true
            and session:questFlag("EVENT_OAK_GOT_PARCEL") == true
            and game.machine:getCurrent() == "overworld"
        if good then print("OK " .. line) else fail(line) end
    end
    handParcel("pokered:OAKS_LAB", "pokered:OAKS_LAB:objects:5")
    handParcel("pokered:OAKS_LAB", "pokered:OAKS_LAB:objects:8")
    handParcel("oaks_lab", "pokered:OAKS_LAB:objects:5")
    handParcel("oaks_lab", "pokered:OAKS_LAB:objects:8")

    local function giveMap(zone)
        local game, dialog, session = playSession(zone, "pokered:BLUES_HOUSE:objects:1", "Daisy", "daisy", 3, 3)
        assert(session:setQuestFlag("EVENT_GOT_POKEDEX", true))
        local first = KantoWorld.tryInteract(game)
        local settled = drain(game, dialog)
        local second = KantoWorld.tryInteract(game)
        local settledAgain = drain(game, dialog)
        local line = string.format(
            "TOWN zone=%s first=%s settled=%s qty=%s flag=%s second=%s settledAgain=%s qty2=%s",
            zone, tostring(first), tostring(settled),
            tostring(session:inventory():quantity("townMap")),
            tostring(session:questFlag("EVENT_GOT_TOWN_MAP")),
            tostring(second), tostring(settledAgain),
            tostring(session:inventory():quantity("townMap")))
        local good = first and settled and second and settledAgain
            and session:inventory():quantity("townMap") == 1
            and session:questFlag("EVENT_GOT_TOWN_MAP") == true
        if good then print("OK " .. line) else fail(line) end
    end
    giveMap("pokered:BLUES_HOUSE")
    giveMap("blues_house")

    local calls = {}
    local originalMake = SpriteFactory.makeSprite
    function SpriteFactory.makeSprite(...)
        local argc = select("#", ...)
        local grid, phase = ...
        calls[#calls + 1] = { grid = grid, phase = phase, argc = argc }
        return originalMake(...)
    end
    local function sameRows(left, right)
        if #left ~= #right then return false end
        for index = 1, #left do
            if left[index] ~= right[index] then return false end
        end
        return true
    end
    local function maskKey(grid)
        local outside = {}
        for y = 1, 16 do outside[y] = {} end
        local queue = {}
        local function seed(x, y)
            if x >= 1 and x <= 16 and y >= 1 and y <= 16 and not outside[y][x] and grid[y]:sub(x, x) == "." then
                outside[y][x] = true
                queue[#queue + 1] = x * 100 + y
            end
        end
        for x = 1, 16 do seed(x, 1); seed(x, 16) end
        for y = 1, 16 do seed(1, y); seed(16, y) end
        local head = 1
        while head <= #queue do
            local value = queue[head]
            head = head + 1
            local x, y = value // 100, value % 100
            seed(x - 1, y); seed(x + 1, y); seed(x, y - 1); seed(x, y + 1)
        end
        local parts = {}
        for y = 1, 16 do
            local row = {}
            for x = 1, 16 do row[x] = outside[y][x] and "." or "#" end
            parts[y] = table.concat(row)
        end
        return table.concat(parts, "/")
    end
    local function transform(grid, oak)
        local out = {}
        for index, row in ipairs(grid) do
            local nextRow = row:gsub("w", ".")
            if oak then nextRow = nextRow:gsub("2", ".") end
            out[index] = nextRow
        end
        return out
    end
    local families = {
        { source = "SPRITE_OAK", key = "oak", oak = true },
        { source = "SPRITE_MOM", key = "mom", oak = false },
        { source = "SPRITE_DAISY", key = "daisy", oak = false },
    }
    for _, family in ipairs(families) do
        local strip = CeruleanContent.sprite(family.source)
        local protected = SpriteFactory.npc[family.key]
        for _, facing in ipairs({ "down", "up", "left", "right" }) do
            local image = CeruleanContent.poseImage(family.source, "stand", facing)
            local same = image == protected[facing]
            print(string.format("STAND %s %s same=%s", family.source, facing, same and "yes" or "no"))
            if not same then fail("stand " .. family.source .. " " .. facing) end
            if facing ~= "right" then
                local index = strip.standing[facing]
                local original = strip.frames[tostring(index)]
                local changed = transform(original, family.oak)
                local grid = SpriteFactory.grids[family.key][facing]
                local exact = sameRows(changed, grid)
                local mask = maskKey(original) == maskKey(changed)
                print(string.format("GRID %s %s exact=%s mask=%s", family.source, facing, exact and "yes" or "no", mask and "yes" or "no"))
                if not exact or not mask then fail("grid " .. family.source .. " " .. facing) end
            end
        end
        local walking = strip.walking or {}
        local count = 0
        for _ in pairs(walking) do count = count + 1 end
        if family.source == "SPRITE_MOM" then
            print("WALK SPRITE_MOM frames=" .. count)
            if count ~= 0 then fail("mom walking frames") end
        else
            for _, facing in ipairs({ "down", "up", "left" }) do
                calls = {}
                local index = walking[facing]
                local original = strip.frames[tostring(index)]
                local changed = transform(original, family.oak)
                CeruleanContent.poseImage(family.source, "walk", facing)
                local call = calls[1]
                local good = call and call.argc == 1 and call.phase == nil and sameRows(call.grid, changed)
                    and maskKey(original) == maskKey(changed)
                print(string.format(
                    "WALK %s %s argc=%s phase=%s grid=%s mask=%s",
                    family.source, facing, call and tostring(call.argc) or "none",
                    call and tostring(call.phase) or "none",
                    call and sameRows(call.grid, changed) and "yes" or "no",
                    maskKey(original) == maskKey(call and call.grid or changed) and "yes" or "no"))
                if not good then fail("walk " .. family.source .. " " .. facing) end
            end
        end
    end
    calls = {}
    local blue = CeruleanContent.poseImage("SPRITE_BLUE", "stand", "down")
    print("BLUE stand=" .. tostring(blue == SpriteFactory.npc.rival.down))
    if blue ~= SpriteFactory.npc.rival.down then fail("blue stand") end
    local oakImages = SpriteFactory.npc.oak
    local momImages = SpriteFactory.npc.mom
    local daisyImages = SpriteFactory.npc.daisy
    local before = {
        CeruleanContent.poseImage("SPRITE_OAK", "stand", "down"),
        CeruleanContent.poseImage("SPRITE_MOM", "stand", "up"),
        CeruleanContent.poseImage("SPRITE_DAISY", "stand", "left"),
    }
    CeruleanContent.releaseDepartedStrips()
    local after = {
        CeruleanContent.poseImage("SPRITE_OAK", "stand", "down"),
        CeruleanContent.poseImage("SPRITE_MOM", "stand", "up"),
        CeruleanContent.poseImage("SPRITE_DAISY", "stand", "left"),
    }
    local kept = SpriteFactory.npc.oak == oakImages and SpriteFactory.npc.mom == momImages
        and SpriteFactory.npc.daisy == daisyImages
        and before[1] == after[1] and before[2] == after[2] and before[3] == after[3]
    print("RELEASE kept=" .. tostring(kept))
    if not kept then fail("release dropped a protected sprite") end
    finish("maps-host ok")
end

if COMMAND == "rival" then
    local names = {
        "lib/oop", "lib/rng", "lib/statemachine", "data/individualData", "domain/individualStats",
        "data/pokemon", "domain/party", "domain/storage", "data/items", "domain/inventory",
        "domain/itemStorage", "domain/worldMotion", "domain/coinWallet", "domain/safariGame",
        "domain/fieldTravel", "domain/decimalInteger", "game/daycare", "domain/gameSession",
        "domain/specimen", "domain/npcTrades", "domain/pokemonCodec", "domain/sessionCodec",
        "domain/pickup", "data/typechart", "battle/dsl", "battle/moves", "domain/items",
        "battle/battle", "game/sourceEvents", "game/trainerEvents", "game/story",
        "game/fieldBattle", "game/battleState",
    }
    for _, name in ipairs(names) do
        if not step("IMPORT " .. name, function() import(name) end) then os.exit(1) end
    end
    local LAB = "authored:oaks_lab:npc:2"
    local LIVE = "pokered:OAKS_LAB:objects:1"
    local COUNTER = { bulbasaur = "charmander", charmander = "squirtle", squirtle = "bulbasaur" }
    local GATE = { root = "overworld", overworld = "explore", settled = true }
    Class("BattleScene")
    function BattleScene:init(battle)
        self.battle = battle
        self.presentationAttached = true
    end
    function BattleScene:exit() end
    local function accept(value) return value end
    local function newSession(stage)
        local session = GameSession.newSession({
            validateWorld = accept, resolveLocation = accept, itemDefinitions = ItemData.definitions,
        }, {
            world = { schema = 1, zones = {}, zone_count = 0 },
            location = { zone_id = "pokered:OAKS_LAB", x = 5, y = 7, facing = "up" },
            seed = 1,
        })
        assert(session:activateRNG())
        local intro = { stage = stage, starter = "charmander", rivalStarter = COUNTER.charmander }
        if stage == "rival_fight" then intro.rivalOutcome = nil end
        local ready, problem = session:setIntro(intro)
        assert(ready, problem)
        local player, why = Specimen.createForSession(session, "charmander", 5, "starter")
        assert(player, why)
        local recruited, reason = session:recruit(player)
        assert(recruited, reason)
        assert(session:inventory():credit(3000))
        return session
    end
    local function makeGame(session)
        local npc = {
            name = "BLUE", trainerID = LIVE, gridX = 5, gridY = 6, facing = "down",
            def = { source_event_id = LIVE, source_sprite = "SPRITE_BLUE" },
            markInteracted = function(self) session:setTrainerDefeated(self.trainerID, true) end,
        }
        local npcManager = { npcs = { npc } }
        function npcManager:getNPCAt(x, y)
            if npc.gridX == x and npc.gridY == y then return npc end
        end
        local game = {
            session = session,
            player = { gridX = 5, gridY = 7, isMoving = false },
            camera = { x = 0, y = 0, reset = function() end },
            npcManager = npcManager,
            machine = {
                change = function() end, getCurrent = function() return "overworld" end,
                push = function() end, get = function() return nil end, depth = function() return 1 end,
            },
            getPlayerPokemon = function() return session:party():active() end,
            offerPartyLearning = function() end,
        }
        game.trainers = TrainerEvents(game)
        currentZone = { stableID = "pokered:OAKS_LAB", width = 20, height = 20 }
        return game, npc
    end
    local function reload(session)
        local record, reason = SessionCodec.encode(session, GATE)
        if not record then return nil, reason end
        local decoded = decodeJson(encode(record))
        local deps = GameSession._state(session).deps
        return SessionCodec.decode(decoded, {
            validateWorld = deps.validateWorld,
            resolveLocation = deps.resolveLocation,
            resolvePlayerLocation = deps.resolvePlayerLocation,
            validateActors = deps.validateActors,
            hiddenActors = deps.hiddenActors,
            itemDefinitions = ItemData.definitions,
        })
    end
    local function fight(kind)
        local session = newSession("rival_fight")
        local enemy, why = Specimen.createForSession(session, COUNTER.charmander, 5, "trainer",
            Specimen.blueTrainerPolicy(LAB))
        if not enemy then return { error = tostring(why) } end
        local game, npc = makeGame(session)
        local duringTalk, duringWhy = game.trainers:approach(npc, "talk")
        local state = BattleState(game)
        state.machine = { change = function() end }
        local entered, problem = pcall(function() state:enter(session:party():active(), enemy, npc) end)
        if not entered then return { error = flatten(problem), during = duringTalk, duringWhy = duringWhy } end
        if kind == "victory" then state.battle.enemy.hp = 0
        else
            for _, mon in ipairs(state.battle.party:members()) do mon.hp = 0 end
        end
        state.battle.outcome = kind
        state.battle.machine:change("ended", kind)
        local ended, endProblem = pcall(function() state.battle:emitEnd() end)
        return {
            session = session, game = game, npc = npc, ended = ended,
            endError = not ended and flatten(endProblem) or nil,
            money = session:inventory():money(), stage = session:getIntro().stage,
            during = duringTalk ~= nil, duringWhy = duringWhy,
        }
    end
    local function after(kind, paid)
        local result = fight(kind)
        if result.error or result.endError or not result.ended then
            fail(kind .. " fight " .. tostring(result.error or result.endError))
            return
        end
        local talk, talkWhy = result.game.trainers:prepare(result.npc, "talk")
        local sight, sightWhy = result.game.trainers:prepare(result.npc, "sight")
        local refusedRecord, refusedWhy = SessionCodec.encode(result.session, GATE)
        local intro = result.session:getIntro()
        local advanced = result.session:setIntro({
            stage = "done", starter = intro.starter, rivalStarter = intro.rivalStarter,
            rivalOutcome = intro.rivalOutcome,
        })
        local loaded, loadWhy = nil, "not-advanced"
        if advanced then loaded, loadWhy = reload(result.session) end
        local loadedTalk, loadedSight = "none", "none"
        if loaded then
            local loadedGame, loadedNpc = makeGame(loaded)
            local _, whyTalk = loadedGame.trainers:prepare(loadedNpc, "talk")
            local _, whySight = loadedGame.trainers:prepare(loadedNpc, "sight")
            loadedTalk, loadedSight = tostring(whyTalk), tostring(whySight)
        end
        local line = string.format(
            "RIVAL kind=%s money=%d stage=%s during=%s talk=%s sight=%s save=%s reloaded=%s loadedTalk=%s loadedSight=%s",
            kind, result.money, tostring(result.stage), tostring(result.during),
            tostring(talkWhy), tostring(sightWhy),
            refusedRecord == nil and "refused" or "saved",
            loaded and tostring(loaded:inventory():money()) or tostring(loadWhy),
            loadedTalk, loadedSight)
        local good = result.during and result.money == paid and result.stage == "goodbye"
            and talk == nil and talkWhy == "unsupported-trainer"
            and sight == nil and sightWhy == "unsupported-trainer"
            and refusedRecord == nil and loaded and loaded:inventory():money() == paid
            and loadedTalk == "unsupported-trainer" and loadedSight == "unsupported-trainer"
        if good then print("OK " .. line) else fail(line) end
    end
    after("victory", 3175)
    after("defeat", 3000)
    finish("rival-host ok")
end
error("unknown command " .. tostring(COMMAND))
"""

_RUN = {}


def _lua(command):
    if command not in _RUN:
        HOST_PATH.write_text(HOST)
        completed = subprocess.run(
            [host_env.lua_binary(), str(HOST_PATH), str(ROOT), command],
            check=False, capture_output=True, text=True,
        )
        _RUN[command] = (completed.returncode, (completed.stdout or "") + (completed.stderr or ""))
    return _RUN[command]


def _has(output, event_id):
    prefix = "HAS " + event_id + " "
    return next(line for line in output.splitlines() if line.startswith(prefix)).rsplit(" ", 1)[-1]


def expect_visible(stage, event_id, dex=False, town=False, parcel=False):
    """Visibility required at the four checked stages. choose stores no starter."""
    if event_id in ("pokered:OAKS_LAB:objects:6", "pokered:OAKS_LAB:objects:7"):
        return not dex
    if event_id in ("pokered:BLUES_HOUSE:objects:1", "pokered:BLUES_HOUSE:objects:3"):
        return not town
    if event_id == "pokered:BLUES_HOUSE:objects:2":
        return town
    if event_id in BALLS:
        if stage in ("pre_oak", "choose"):
            return True
        species = BALLS[event_id]
        return species not in ("charmander", "squirtle")
    if event_id == "pokered:PALLET_TOWN:objects:1":
        return stage == "pre_oak"
    if event_id == "pokered:OAKS_LAB:objects:8":
        return False
    if event_id == OAK1:
        return stage != "pre_oak"
    if event_id == "pokered:OAKS_LAB:objects:1":
        if stage in ("pre_oak", "choose", "pre_rival"):
            return True
        return parcel
    if event_id.startswith("authored:"):
        return True
    raise AssertionError(event_id)


def _index_counts():
    catalog = json.loads((ROOT / "Source/data/contentCache/catalog.json").read_text())
    counts = {}
    cache = ROOT / "Source/data/contentCache"
    for name in catalog["packages"].values():
        for suffix in ("events-events", "events-signs", "trainers-trainers"):
            records = json.loads((cache / f"{name}-{suffix}.json").read_text())["records"]
            for event_id in records:
                counts[event_id] = counts.get(event_id, 0) + 1
    return counts


class PalletImportedMapTests(unittest.TestCase):
    def test_registered_ids_are_once_and_oak1_stays_out(self):
        pins = json.loads((ROOT / "tools/references/content-cache.json").read_text())
        excluded_maps = pins["package_exclusions"]["data/zRemainder/"]["maps"]
        for map_id in KEPT_MAPS:
            self.assertIn(map_id, excluded_maps)
        for map_id in ("pokered:PALLET_TOWN", "pokered:OAKS_LAB", "pokered:BLUES_HOUSE"):
            self.assertNotIn(map_id, excluded_maps)
        self.assertEqual(pins["package_exclusions"]["data/zRemainder/"]["ids"], list(EXCLUDED))
        counts = _index_counts()
        for event_id in REGISTERED:
            self.assertEqual(counts.get(event_id, 0), 1, event_id)
        for event_id in (*EXCLUDED, OAK1):
            self.assertEqual(counts.get(event_id, 0), 0, event_id)
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        for event_id in REGISTERED:
            self.assertEqual(_has(output, event_id), "true", output)
        for event_id in (*EXCLUDED, OAK1):
            self.assertEqual(_has(output, event_id), "false", output)

    def test_pages_render_registered_signs_and_events(self):
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        for event_id in REGISTERED:
            page = next(line for line in output.splitlines() if line.startswith("PAGE " + event_id + " "))
            self.assertGreater(len(page.split(" ", 2)[-1].strip()), 0, page)

    def test_visibility_matches_the_story_in_both_labs_and_towns(self):
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        lines = {line for line in output.splitlines() if line.startswith("SEE ")}
        for zone in ZONES:
            for stage in STAGES:
                for event_id in ACTORS:
                    expected = "true" if expect_visible(stage, event_id) else "false"
                    self.assertIn(f"SEE {zone} {stage} {event_id} {expected}", lines, output)
        self.assertIn("SEE parcel done pokered:OAKS_LAB:objects:1 true", lines)
        self.assertIn("SEE dex done pokered:OAKS_LAB:objects:6 false", lines)
        self.assertIn("SEE dex done pokered:OAKS_LAB:objects:1 false", lines)
        self.assertIn("SEE town done pokered:BLUES_HOUSE:objects:1 false", lines)
        self.assertIn("SEE town done pokered:BLUES_HOUSE:objects:2 true", lines)
        self.assertIn("SEE town done pokered:BLUES_HOUSE:objects:3 false", lines)

    def test_parcel_is_handed_once_in_either_lab(self):
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        for zone in ("pokered:OAKS_LAB", "oaks_lab"):
            for event_id in (OAK1, "pokered:OAKS_LAB:objects:8"):
                self.assertIn(f"OK PARCEL zone={zone} id={event_id} ", output)

    def test_town_map_is_given_once(self):
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        self.assertIn("OK TOWN zone=pokered:BLUES_HOUSE ", output)
        self.assertIn("OK TOWN zone=blues_house ", output)

    def test_lab_rival_does_not_battle_again_after_the_intro_fight(self):
        code, output = _lua("rival")
        self.assertEqual(code, 0, output)
        self.assertIn("OK RIVAL kind=victory money=3175 ", output)
        self.assertIn("OK RIVAL kind=defeat money=3000 ", output)
        self.assertIn("rival-host ok", output)

    def test_oak_mom_and_daisy_frames_use_the_protected_sprites(self):
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        for source in ("SPRITE_OAK", "SPRITE_MOM", "SPRITE_DAISY"):
            for facing in ("down", "up", "left", "right"):
                self.assertIn(f"STAND {source} {facing} same=yes", output)
            if source != "SPRITE_MOM":
                for facing in ("down", "up", "left"):
                    self.assertIn(f"GRID {source} {facing} exact=yes mask=yes", output)
                    self.assertIn(f"WALK {source} {facing} argc=1 phase=nil grid=yes mask=yes", output)
        self.assertIn("WALK SPRITE_MOM frames=0", output)
        self.assertIn("BLUE stand=true", output)
        endgame = json.loads((ROOT / "Source/data/zEndgame/sprites.json").read_text())["sprites"]["SPRITE_OAK"]
        remainder = json.loads((ROOT / "Source/data/zRemainder/sprites.json").read_text())["sprites"]["SPRITE_OAK"]
        self.assertEqual(endgame, remainder)

    def test_departed_strips_keep_protected_oak_mom_and_daisy(self):
        code, output = _lua("maps")
        self.assertEqual(code, 0, output)
        self.assertIn("RELEASE kept=true", output)

    def test_red_and_blue_sprite_files_match_the_tip(self):
        for relative in (
            "Source/world/sprites/red.lua",
            "Source/world/sprites/rival.lua",
            "Source/world/sprites/oak.lua",
            "Source/world/sprites/mom.lua",
            "Source/world/sprites/daisy.lua",
        ):
            committed = subprocess.check_output(["git", "show", f"{TIP}:{relative}"])
            self.assertEqual((ROOT / relative).read_bytes(), committed, relative)


if __name__ == "__main__":
    unittest.main()
