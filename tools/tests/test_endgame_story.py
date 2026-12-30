"""League story generated from pinned pokered, and the decisions that read it."""
from tools.tests import _env as host_env
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.generate_endgame_story import OUTPUT, build

ROOT = Path(__file__).resolve().parents[2]
POKERED = host_env.pokered_reference()


def lua_binary():
    for name in ('lua', 'lua5.4'):
        found = shutil.which(name)
        if found:
            return found
    raise AssertionError('Lua 5.4 is required')


LUA_RESERVED = {
    'and', 'break', 'do', 'else', 'elseif', 'end', 'false', 'for', 'function',
    'goto', 'if', 'in', 'local', 'nil', 'not', 'or', 'repeat', 'return', 'then',
    'true', 'until', 'while',
}


def lua_literal(value, level=0):
    if value is None:
        return 'nil'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        while True:
            marker = ']' + ('=' * level) + ']'
            if marker not in value:
                eq = '=' * level
                return f'[{eq}[{value}]{eq}]'
            level += 1
    if isinstance(value, list):
        return '{' + ','.join(lua_literal(item, level) for item in value) + '}'
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if isinstance(key, str) and key.isidentifier() and key not in LUA_RESERVED:
                parts.append(f'{key}={lua_literal(item, level)}')
            else:
                quoted = json.dumps(key) if isinstance(key, str) else lua_literal(key, level)
                parts.append(f'[{quoted}]={lua_literal(item, level)}')
        return '{' + ','.join(parts) + '}'
    raise TypeError(type(value))


PLANT_FOLLOWUP = r'''-- Power Plant follow-up. ROOT and MODE are set by the runner.
playdate = { file = { run = function() end }, graphics = {} }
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
        if c == "-" or c:match("%d") then return parse_number() end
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
local function integer(n, low, high)
    return type(n) == "number" and n % 1 == 0 and n >= low and n <= high
end
local function primitive(value, visited)
    local kind = type(value)
    if kind == "boolean" or kind == "string" then return value end
    if kind == "number" then return value end
    assert(kind == "table" and getmetatable(value) == nil, "primitive table required")
    visited = visited or {}
    assert(not visited[value], "cyclic data")
    visited[value] = true
    local out = {}
    for key, item in pairs(value) do
        out[key] = primitive(item, visited)
    end
    visited[value] = nil
    return out
end
local function array(value, limit)
    if type(value) ~= "table" or getmetatable(value) ~= nil or #value > limit then return false end
    local count = 0
    for key in pairs(value) do
        if not integer(key, 1, #value) then return false end
        count = count + 1
    end
    return count == #value
end
Party = {}
Party._integer, Party._primitive, Party._array = integer, primitive, array
function Party._validPokemon(mon)
    return type(mon) == "table" and type(mon.is) == "function" and mon:is("Pokemon")
        and pokemonData[mon.species] ~= nil and mon.maxHP == 1 and mon.hp == 1
end
pokemonData = setmetatable({}, {__index = function() return true end})
Inventory = { MONEY_LIMIT = 999999 }
GameSession = { _copy = primitive, activeRNGSession = function() return session end }
dofile(ROOT .. "/tools/tests/playdate_import_stub.lua")
import "game/sourceEvents"
import "data/items"
import "domain/sourceEncounters"
import "game/fieldBattle"
import "world/sourceActors"
import "game/kantoWorld"
import "game/endgameStory"

local cries = {}
KantoAudio = {}
function KantoAudio.playCry(species)
    cries[#cries + 1] = species
    return true
end
RulesRNG = {}
function RulesRNG.snapshot() return { seed = 1 } end
function RulesRNG.new()
    return { restore = function() end, snapshot = function() return { seed = 1 } end }
end
Specimen = {}
function Specimen.create(species, level, kind)
    assert(kind == "wild", "wild specimen")
    local enemy = { species = species, level = level, maxHP = 1, hp = 1 }
    function enemy:is(name) return name == "Pokemon" end
    function enemy:isAlive() return self.hp > 0 end
    return enemy
end
HideoutTowerController = { advance = function() return false end }

local lead = { species = "pikachu", maxHP = 1, hp = 1 }
function lead:is(name) return name == "Pokemon" end
function lead:isAlive() return self.hp > 0 end
local party = {
    firstUsable = function() return 1 end,
    active = function() return lead end,
    get = function() return lead end,
}
session = { _flags = {}, _items = {}, _pending = nil, _receipt = nil }
function session:questFlag(id) return self._flags[id] == true end
function session:flags() return { quest = self._flags } end
function session:party() return party end
function session:inventory() return { quantity = function() return 0 end } end
function session:getIntro() return { stage = "done" } end
function session:introStage() return "done" end
function session:fieldWorldEpoch() return 1 end
function session:prepareSourceEncounter(request, location)
    if self._pending then return nil, "source-encounter-already-active" end
    local ok, prepared = pcall(SourceEncounters.prepare, self, request, location)
    if not ok then return nil, tostring(prepared) end
    self._pending = prepared
    return prepared.token, prepared.enemy
end
function session:sourceEncounterToken(enemy)
    local prepared = self._pending
    return prepared and prepared.enemy == enemy and prepared.token or nil
end
function session:cancelSourceEncounter() self._pending = nil end
function session:takeSourceReceipt(id)
    local receipt = self._receipt
    if not receipt or receipt.id ~= id then return nil end
    self._receipt = nil
    return receipt
end
function session:transact(expected, changes)
    for id, value in pairs(expected.flags or {}) do
        if self:questFlag(id) ~= value then return false, "stale-flag" end
    end
    for id, quantity in pairs(expected.items or {}) do
        if self._items[id] ~= quantity then return false, "stale-item" end
    end
    for id, value in pairs(changes.flags or {}) do self._flags[id] = value end
    for _, step in ipairs(changes.items or {}) do
        assert(step.op == "add", "item grant")
        self._items[step.id] = (self._items[step.id] or 0) + step.quantity
    end
    return true
end

local function shown(id)
    local meta = EndgameStory.actorMetadata(id)
    for _, condition in ipairs(meta.visibility or {}) do
        if (session:questFlag(condition.id) == true) ~= condition.equals then return false end
    end
    return true
end
local function snapshot()
    return primitive({ flags = session._flags, items = session._items })
end
local function reload(blob)
    session._flags = primitive(blob.flags)
    session._items = primitive(blob.items)
    session._pending = nil
    session._receipt = nil
end
local fullOf = {}
local function clear_progress()
    session._flags = {}
    session._items = {}
    session._pending = nil
    session._receipt = nil
    lead.hp = 1
    for key in pairs(fullOf) do fullOf[key] = nil end
end

EndgameStory.install()
assert(PostgameStory == nil, "postgame chunk loaded before the Hall")

local started = nil
local event = { epoch = 0, active = false }
currentName = "overworld"
function event:valid() return self.active end
function event:isTop() return currentName == "event" end
function event:source(labels, callback)
    self.openedLabel = labels[1]
    self.onConfirm = callback
end
function event:advance()
    HideoutTowerController.advance(self)
end
function event:fail(reason) error(reason, 0) end
function event:finish()
    self.active = false
    currentName = "overworld"
end
function event:enter(id)
    self.epoch = self.epoch + 1
    self.active = true
    self.id = id
    self.session = session
    self.game = game
    self.player = game.player
    self.openedLabel = nil
    self.onConfirm = nil
    self.endgameScene = nil
    self.postgameScene = nil
    local observation = {
        flags = session._flags, items = session._items, intro = "done", trainers = {},
        can_add = {
            carbos = fullOf.carbos ~= true,
            hpUp = fullOf.hpUp ~= true,
            rareCandy = fullOf.rareCandy ~= true,
            tm25 = fullOf.tm25 ~= true,
            tm33 = fullOf.tm33 ~= true,
        },
        source_receipt = session:takeSourceReceipt(id),
    }
    self.plan = SourceEvents.plan(id, observation)
    if self.plan.scene == "endgame" or self.plan.scene == "postgame" then
        assert(HideoutTowerController.advance(self) == true, "scene did not take the talk")
    elseif self.plan.expected then
        local ok, reason = session:transact(self.plan.expected, self.plan.changes)
        assert(ok, reason)
        self.granted = true
    end
    self.status = self.plan.status
end
local machine = {}
function machine:getCurrent() return currentName end
function machine:depth() return 1 end
function machine:get(name)
    if name == "event" then return event end
    if name == "battle" then return {} end
    if name == "overworld" then
        return { sub = { getCurrent = function() return "explore" end } }
    end
end
function machine:push(name, id)
    assert(currentName == "overworld" and name == "event", "push")
    currentName = "event"
    event:enter(id)
end
function machine:change(name, requested, enemy)
    assert(name == "battle", "battle")
    assert(requested == lead, "lead")
    currentName = "battle"
    started = { species = enemy.species, level = enemy.level }
end
currentZone = {
    stableID = "pokered:POWER_PLANT", width = 50, height = 40,
    isSliceReady = function() return false end,
}
PCTerminals = { tryInteract = function() return false end }
local actor = { gridX = 4, gridY = 9, def = {}, faceTowards = function() end }
local player = { gridX = 4, gridY = 10, facing = "up", isMoving = false }
function player:getFacingTile()
    if self.facing == "up" then return self.gridX, self.gridY - 1 end
    if self.facing == "down" then return self.gridX, self.gridY + 1 end
    if self.facing == "left" then return self.gridX - 1, self.gridY end
    return self.gridX + 1, self.gridY
end
local npcManager = { motion = { requestInteraction = function() return false end } }
function npcManager:getNPCAt(x, y)
    if x == actor.gridX and y == actor.gridY then return actor end
end
game = {
    player = player, session = session, machine = machine, npcManager = npcManager,
    getPlayerPokemon = function() return lead end,
}

local function reset_battle()
    currentName = "overworld"
    started = nil
    cries = {}
    event.epoch = 0
    event.active = false
    event.onConfirm = nil
    event.openedLabel = nil
    event.plan = nil
    event.endgameScene = nil
    event.postgameScene = nil
    event.granted = nil
    event.status = nil
    session._pending = nil
    lead.hp = 1
end
local function press_a(id, x, y)
    reset_battle()
    currentZone.stableID = "pokered:POWER_PLANT"
    actor.gridX, actor.gridY = x, y
    actor.def.source_event_id = id
    player.gridX, player.gridY, player.facing = x, y + 1, "up"
    return KantoWorld.tryInteract(game)
end
local function confirm()
    assert(type(event.onConfirm) == "function", "cry text was not opened")
    event.onConfirm()
end
local function finish_battle(kind)
    local prepared = assert(session._pending, "no pending encounter")
    local enemy = prepared.enemy
    local won = kind == "victory"
    if kind == "victory" then enemy.hp = 0 end
    if kind == "defeat" then lead.hp = 0 end
    local battle = {
        session = session, party = party, player = lead, enemy = enemy,
        emittingEnd = true, endEmitted = true, outcome = kind,
    }
    function battle:hasUsablePlayer() return kind ~= "defeat" end
    if kind == "caught" then
        local result = {}
        prepared.capture = { caught = true, enemy = enemy, result = result }
        battle.caughtPokemon = enemy
        battle.captureResult = result
    end
    prepared.phase = "active"
    prepared.battle = battle
    prepared.fieldEpoch = session:fieldWorldEpoch()
    local terminal = SourceEncounters.terminal(session, prepared, battle, won, kind)
    for flag, value in pairs(terminal.flags) do session._flags[flag] = value end
    if kind ~= "defeat" and terminal.completed then
        session._receipt = { id = prepared.id, zone_id = prepared.zone_id, confirmed = true,
            kind = kind, completed = true }
    end
    session._pending = nil
    return terminal
end

local function check(actual, expected, label)
    if actual ~= expected then
        error(label .. " got " .. tostring(actual) .. " expected " .. tostring(expected), 0)
    end
end

-- pokered af519899 data/maps/objects/PowerPlant.asm objects 2-8.
-- scripts/PowerPlant.asm hides each with its EVENT_BEAT_POWER_PLANT_VOLTORB flag.
local remainingStatics = {
    {id = "pokered:POWER_PLANT:objects:2", species = "voltorb", level = 40, x = 32, y = 18,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_1", text = "_PowerPlantVoltorbBattleText"},
    {id = "pokered:POWER_PLANT:objects:3", species = "voltorb", level = 40, x = 21, y = 25,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_2", text = "_PowerPlantVoltorbBattleText"},
    {id = "pokered:POWER_PLANT:objects:4", species = "electrode", level = 43, x = 25, y = 18,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_3", text = "_PowerPlantVoltorbBattleText"},
    {id = "pokered:POWER_PLANT:objects:5", species = "voltorb", level = 40, x = 23, y = 34,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_4", text = "_PowerPlantVoltorbBattleText"},
    {id = "pokered:POWER_PLANT:objects:6", species = "voltorb", level = 40, x = 26, y = 28,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_5", text = "_PowerPlantVoltorbBattleText"},
    {id = "pokered:POWER_PLANT:objects:7", species = "electrode", level = 43, x = 21, y = 14,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_6", text = "_PowerPlantVoltorbBattleText"},
    {id = "pokered:POWER_PLANT:objects:8", species = "voltorb", level = 40, x = 37, y = 32,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_7", text = "_PowerPlantVoltorbBattleText"},
}
local allStatics = {
    {id = "pokered:POWER_PLANT:objects:1", species = "voltorb", level = 40, x = 9, y = 20,
        flag = "EVENT_BEAT_POWER_PLANT_VOLTORB_0", text = "_PowerPlantVoltorbBattleText"},
}
for _, row in ipairs(remainingStatics) do allStatics[#allStatics + 1] = row end
allStatics[#allStatics + 1] = {id = "pokered:POWER_PLANT:objects:9", species = "zapdos", level = 50, x = 4, y = 9,
    flag = "EVENT_BEAT_ZAPDOS", text = "_PowerPlantZapdosBattleText", cry = "zapdos"}
-- objects 11-14. TM_THUNDER is tm25 and TM_REFLECT is tm33.
local remainingItems = {
    {id = "pokered:POWER_PLANT:objects:11", item = "hpUp"},
    {id = "pokered:POWER_PLANT:objects:12", item = "rareCandy"},
    {id = "pokered:POWER_PLANT:objects:13", item = "tm25"},
    {id = "pokered:POWER_PLANT:objects:14", item = "tm33"},
}
local allItems = {
    {id = "pokered:POWER_PLANT:objects:10", item = "carbos"},
}
for _, row in ipairs(remainingItems) do allItems[#allItems + 1] = row end

local function start_static(row)
    clear_progress()
    check(press_a(row.id, row.x, row.y), true, row.id .. " talk")
    check(event.openedLabel, row.text, row.id .. " text")
    if row.cry then
        check(#cries, 1, row.id .. " cry count")
        check(cries[1], row.cry, row.id .. " cry")
    else
        check(#cries, 0, row.id .. " does not cry")
    end
    confirm()
    check(started.species, row.species, row.id .. " species")
    check(started.level, row.level, row.id .. " level")
end

local function outcome(row, kind)
    start_static(row)
    local terminal = finish_battle(kind)
    local completed = kind ~= "defeat"
    check(terminal.completed == true, completed, row.id .. " " .. kind .. " completed")
    check(session:questFlag(row.flag), completed, row.id .. " " .. kind .. " flag")
    check(shown(row.id), not completed, row.id .. " " .. kind .. " visibility")
    local saved = snapshot()
    clear_progress()
    reload(saved)
    check(session:questFlag(row.flag), completed, row.id .. " " .. kind .. " flag after reload")
    check(shown(row.id), not completed, row.id .. " " .. kind .. " visibility after reload")
    if completed then
        check(press_a(row.id, row.x, row.y), true, row.id .. " talk after " .. kind)
        check(started, nil, row.id .. " " .. kind .. " does not battle again")
    end
end

local function grant_item(row)
    clear_progress()
    session._items[row.item] = 1
    fullOf[row.item] = true
    check(press_a(row.id, 7, 25), true, row.id .. " full talk")
    check(event.plan.status, "pickup-full", row.id .. " full status")
    check(event.plan.steps[1].labels[1], "_NoMoreRoomForItemText", row.id .. " full text")
    check(event.granted == true, false, row.id .. " full does not grant")
    check(session._items[row.item], 1, row.id .. " full keeps the stack")
    check(session:questFlag("PICKUP:" .. row.id), false, row.id .. " full leaves the ball")
    fullOf[row.item] = nil
    session._items[row.item] = nil
    check(press_a(row.id, 7, 25), true, row.id .. " grant talk")
    check(event.granted, true, row.id .. " granted")
    check(session._items[row.item], 1, row.id .. " one")
    check(session:questFlag("PICKUP:" .. row.id), true, row.id .. " flag")
    check(event.plan.steps[1].labels[1], "_FoundItemText", row.id .. " found text")
    local saved = snapshot()
    clear_progress()
    reload(saved)
    check(session._items[row.item], 1, row.id .. " survives reload")
    check(session:questFlag("PICKUP:" .. row.id), true, row.id .. " flag survives reload")
    check(press_a(row.id, 7, 25), true, row.id .. " second talk")
    check(event.granted == true, false, row.id .. " is not granted twice")
    check(event.plan.status, "already-complete", row.id .. " stays taken")
    check(session._items[row.item], 1, row.id .. " stays one")
end

if MODE == "statics" then
    for _, row in ipairs(remainingStatics) do
        for _, kind in ipairs({"victory", "caught", "run", "defeat"}) do
            outcome(row, kind)
        end
    end
    print("power-plant-statics ok")
elseif MODE == "items" then
    for _, row in ipairs(remainingItems) do
        grant_item(row)
    end
    print("power-plant-items ok")
elseif MODE == "release" then
    local ids = {}
    for index = 1, 14 do ids[index] = "pokered:POWER_PLANT:objects:" .. index end
    local handlers, contents = {}, {}
    for _, id in ipairs(ids) do
        assert(SourceEvents.has(id), "missing " .. id)
        handlers[id] = SourceEventHandlers[id]
        contents[id] = SourceEvents.descriptor(id).content
    end
    dofile(SOURCE .. "game/postgameStory.lua")
    PostgameStory.ensureRuntime()
    PostgameStory.ensureRuntime()
    local function same_registration(where)
        for _, id in ipairs(ids) do
            assert(SourceEvents.has(id), where .. " dropped " .. id)
            assert(SourceEvents.descriptor(id).content == contents[id], where .. " reregistered " .. id)
            assert(SourceEventHandlers[id] == handlers[id], where .. " handler replaced " .. id)
        end
    end
    same_registration("loaded")
    local function exercise(where)
        for _, row in ipairs(allStatics) do
            start_static(row)
        end
        for _, row in ipairs(allItems) do
            clear_progress()
            check(press_a(row.id, 7, 25), true, where .. " " .. row.id)
            check(session._items[row.item], 1, where .. " " .. row.item)
            check(session:questFlag("PICKUP:" .. row.id), true, where .. " " .. row.id .. " flag")
        end
    end
    exercise("loaded")
    local released = PostgameStory.releaseContinueData()
    check(released, true, "postgame data was held")
    same_registration("released")
    exercise("released")
    print("power-plant-release ok")
else
    error("unknown mode " .. tostring(MODE))
end
'''

LEAGUE_FOLLOWUP = r'''-- League follow-up. ROOT and MODE are set by the runner.
playdate = { file = { run = function() end }, graphics = {} }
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
        if c == "-" or c:match("%d") then return parse_number() end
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
local function integer(n, low, high)
    return type(n) == "number" and n % 1 == 0 and n >= low and n <= high
end
local function primitive(value, visited)
    local kind = type(value)
    if kind == "boolean" or kind == "string" or kind == "number" then return value end
    assert(kind == "table" and getmetatable(value) == nil, "primitive table required")
    visited = visited or {}
    assert(not visited[value], "cyclic data")
    visited[value] = true
    local out = {}
    for key, item in pairs(value) do
        out[key] = primitive(item, visited)
    end
    visited[value] = nil
    return out
end
local function array(value, limit)
    if type(value) ~= "table" or getmetatable(value) ~= nil or #value > limit then return false end
    local count = 0
    for key in pairs(value) do
        if not integer(key, 1, #value) then return false end
        count = count + 1
    end
    return count == #value
end
Party = {}
Party._integer, Party._primitive, Party._array = integer, primitive, array
function Party._validPokemon() return false end
pokemonData = setmetatable({}, {__index = function() return true end})
Inventory = { MONEY_LIMIT = 999999 }
local starter = "charmander"
session = { _flags = {}, _items = {}, _trainers = {}, _can_add = { tm27 = true } }
function session:questFlag(id) return self._flags[id] == true end
function session:setQuestFlag(id, value) self._flags[id] = value == true end
function session:flags() return { quest = self._flags } end
function session:trainerDefeated(id) return self._trainers[id] == true end
function session:setTrainerDefeated(id, value) self._trainers[id] = value == true end
function session:hasBadge(name)
    if name == "boulder" then return self:questFlag("BADGE_BOULDER") end
    return false
end
function session:getIntro() return { stage = "done", starter = starter } end
function session:introStage() return "done" end
function session:inventory()
    return { money = function() return 3000 end, quantity = function() return 0 end }
end
function session:halveMoneyOnBlackout() return true end
function session:resolvePickupBattle() return true end
function session:resolveSourceEncounter() return true end
function session:transact(expected, changes)
    for id, value in pairs(expected.flags or {}) do
        if self:questFlag(id) ~= value then return false, "stale-flag " .. tostring(id) end
    end
    for id, quantity in pairs(expected.items or {}) do
        if (self._items[id] or 0) ~= quantity then return false, "stale-item " .. tostring(id) end
    end
    for id, value in pairs(expected.trainers or {}) do
        if self:trainerDefeated(id) ~= value then return false, "stale-trainer " .. tostring(id) end
    end
    for id, value in pairs(changes.flags or {}) do self._flags[id] = value end
    for _, step in ipairs(changes.items or {}) do
        assert(step.op == "add", "item grant")
        self._items[step.id] = (self._items[step.id] or 0) + step.quantity
    end
    for id, value in pairs(changes.trainers or {}) do self._trainers[id] = value end
    return true
end
local party = {}
function party:count() return 1 end
function party:get() return { species = "pikachu", level = 42, name = "SPARK" } end
function party:allFainted() return fainted == true end
function party:healAll() end
function party:switch() return true end
function party:firstUsable() return 1 end
function session:party() return party end
GameSession = { _copy = primitive, activeRNGSession = function() return session end }
ShippedDataPolicy = {
    immutableContent = function() return false end,
    regionDeclarations = function() return false end,
    maps = function() return false end,
}
dofile(ROOT .. "/tools/tests/playdate_import_stub.lua")
import "game/sourceEvents"
import "world/sourceMaps"
import "world/sourceActors"
import "game/kantoWorld"
import "game/endgameStory"
import "data/ceruleanContent"
import "game/ceruleanRoutes"
function Class(name)
    local cls = {}
    cls.__index = cls
    cls.__name = name
    function cls:extends() return self end
    setmetatable(cls, {__call = function(_, ...)
        local instance = setmetatable({}, cls)
        if instance.init then instance:init(...) end
        return instance
    end})
    _G[name] = cls
    return cls
end
State = Class("State")
import "game/trainerEvents"
dofile(SOURCE .. "game/battleState.lua")
FieldBattle = FieldBattle or {}
function FieldBattle.resolveSourceEncounter() return true, nil end
Story = {
    get = function() return { stage = "done" } end,
    notifyBattleEnd = function() end,
}

local function check(actual, expected, label)
    if actual ~= expected then
        error(label .. " got " .. tostring(actual) .. " expected " .. tostring(expected), 0)
    end
end

EndgameStory.install()
assert(PostgameStory == nil, "postgame chunk loaded before the Hall")
local THIEF = "pokered:CERULEAN_CITY:objects:2"
local NUGGET = "pokered:ROUTE_24:objects:1"
if not SourceEvents.trainerDefinition(THIEF) then
    local function rocket(id, species, level, payout)
        return {id = id, map_id = "pokered:" .. id:match("^pokered:([^:]+):"), name = "ROCKET",
            sprite_source = "SPRITE_ROCKET", sight_range_cells = 0, talk_only = true,
            party = {{species = species, level = level}}, payout = payout}
    end
    SourceEvents.registerTrainerSource("league-probe-rockets", function()
        return {
            [THIEF] = rocket(THIEF, "machop", 17, 510),
            [NUGGET] = rocket(NUGGET, "ekans", 15, 450),
        }
    end)
end
CeruleanRoutes.install({reconcileActors = function() end})
SourceEvents.registerWorldHooks(CeruleanRoutes.ROUTE, {explore = CeruleanRoutes.check})

local GIOVANNI = "pokered:VIRIDIAN_GYM:objects:1"
local RIVAL = "pokered:ROUTE_22:objects:2"
local FIRST = "pokered:ROUTE_22:objects:1"
local LORELEI = "pokered:LORELEIS_ROOM:objects:1"
local CHAMP = "pokered:CHAMPIONS_ROOM:objects:1"
session:setTrainerDefeated(FIRST, true)

currentName = "overworld"
local event = {}
local dialogs = 0
local blackouts = 0
fainted = false
local machine = {}
function machine:getCurrent() return currentName end
function machine:depth() return 1 end
function machine:get(name)
    if name == "event" then return event end
    if name == "overworld" then
        return { sub = { getCurrent = function() return "explore" end } }
    end
    return {}
end
function machine:push(name, id, options)
    if name == "dialog" then
        dialogs = dialogs + 1
        return
    end
    assert(currentName == "overworld" and name == "event", "push " .. tostring(name))
    currentName = "event"
    event.id = id
    event.options = options
    local trainersSeen = {}
    if session:trainerDefeated(id) then trainersSeen[id] = true end
    event.plan = SourceEvents.plan(id, {
        flags = session._flags, items = session._items, intro = "done", trainers = trainersSeen,
        can_add = session._can_add, starter = starter, mode = options and options.mode,
        receipt = options and options.receipt,
    })
end
function machine:change() end
currentZone = { isSliceReady = function() return false end }
PCTerminals = { tryInteract = function() return false end }
local actor = { def = {}, faceTowards = function() end }
local player = { facing = "up", isMoving = false }
function player:getFacingTile()
    if self.facing == "up" then return self.gridX, self.gridY - 1 end
    if self.facing == "down" then return self.gridX, self.gridY + 1 end
    if self.facing == "left" then return self.gridX - 1, self.gridY end
    return self.gridX + 1, self.gridY
end
local npcManager = { npcs = { actor }, motion = { requestInteraction = function() return false end } }
function npcManager:getNPCAt(x, y)
    if x == actor.gridX and y == actor.gridY then return actor end
end
local lead = { hp = 1, isAlive = function(self) return self.hp > 0 end, resetStages = function() end }
local game = { player = player, session = session, machine = machine, npcManager = npcManager }
function game:getPlayerPokemon() return lead end
function game:returnToCheckpoint() blackouts = blackouts + 1 end
function game:offerPartyLearning(callback) callback() end
local trainers = TrainerEvents(game)

local function use(name)
    local entry = SourceMaps.entry(name)
    currentZone.stableID = entry.id
    currentZone.width = entry.width
    currentZone.height = entry.height
    currentZone.padding = entry.padding
    local rows = {}
    for y = 1, entry.height do
        local row = {}
        for x = 1, entry.width do row[x] = 0 end
        rows[y] = row
    end
    currentZone.collision = rows
    return entry
end
local function place(sourceX, sourceY)
    player.gridX = sourceX + currentZone.padding
    player.gridY = sourceY
    player.isMoving = false
    player.facing = "up"
    currentName = "overworld"
    event.plan, event.id, event.options = nil, nil, nil
end
local function explore()
    currentName = "overworld"
    player.isMoving = false
    event.plan, event.id, event.options = nil, nil, nil
    SourceEvents.worldHook("explore", game)
    return event.id, event.plan, event.options
end
local function enter_room()
    currentName = "overworld"
    SourceEvents.worldHook("onEnter", game)
end
local function talk_at(sourceX, sourceY, id)
    actor.gridX = sourceX + currentZone.padding
    actor.gridY = sourceY
    actor.def.source_event_id = id
    player.gridX = actor.gridX
    player.gridY = actor.gridY + 1
    player.facing = "up"
    player.isMoving = false
    currentName = "overworld"
    event.plan, event.id = nil, nil
    local talked = KantoWorld.tryInteract(game)
    return talked, event.id, event.plan
end
local function later(id, extra)
    local trainersSeen = {}
    if session:trainerDefeated(id) then trainersSeen[id] = true end
    local observation = {
        flags = session._flags, items = session._items, intro = "done", trainers = trainersSeen,
        can_add = session._can_add, starter = starter,
    }
    if extra then
        for key, value in pairs(extra) do observation[key] = value end
    end
    return SourceEvents.plan(id, observation)
end
local function win(id)
    local expected = {flags = {}, items = {}, trainers = {[id] = session:trainerDefeated(id)}}
    local changes = {flags = {}, items = {}, trainers = {[id] = true}}
    SourceEvents.victoryChanges(id, session, expected, changes)
    local ok, reason = session:transact(expected, changes)
    assert(ok, reason or "victory transact")
end
local function party_line(id)
    local row = trainers:definition(id)
    local parts = {}
    for index, mon in ipairs(row.party) do
        parts[index] = mon.species .. ":" .. tostring(mon.level)
    end
    return table.concat(parts, ",")
end
local function snapshot()
    return primitive({ flags = session._flags, trainers = session._trainers, items = session._items })
end
local function reload(blob)
    session._flags = primitive(blob.flags)
    session._trainers = primitive(blob.trainers)
    session._items = primitive(blob.items)
end
local function roundtrip(trueFlags, falseFlags, falseTrainers)
    local saved = snapshot()
    for _, name in ipairs(trueFlags or {}) do session:setQuestFlag(name, false) end
    for _, name in ipairs(falseFlags or {}) do session:setQuestFlag(name, true) end
    for _, id in ipairs(falseTrainers or {}) do session:setTrainerDefeated(id, true) end
    reload(saved)
    for _, name in ipairs(trueFlags or {}) do
        check(session:questFlag(name), true, "reloaded " .. name)
    end
    for _, name in ipairs(falseFlags or {}) do
        check(session:questFlag(name), false, "reloaded clear " .. name)
    end
    for _, id in ipairs(falseTrainers or {}) do
        check(session:trainerDefeated(id), false, "reloaded trainer " .. id)
    end
end

local function beat_giovanni()
    use("ViridianGym")
    local talked, id, plan = talk_at(2, 1, GIOVANNI)
    check(talked, true, "giovanni talk")
    check(id, GIOVANNI, "giovanni dispatch")
    check(plan.status, "trainer-battle", "giovanni battle")
    win(GIOVANNI)
end

if MODE == "flags" then
    beat_giovanni()
    roundtrip({
        "EVENT_BEAT_VIRIDIAN_GYM_GIOVANNI", "BADGE_EARTH",
        "EVENT_2ND_ROUTE22_RIVAL_BATTLE", "EVENT_ROUTE22_RIVAL_WANTS_BATTLE",
    })

    use("Route23")
    place(10, 35)
    local id, plan = explore()
    check(id, "pokered:ROUTE_23:objects:1", "earth guard")
    check(plan.status, "ready", "earth guard accepts")
    local ok, reason = session:transact(plan.expected, plan.changes)
    assert(ok, reason or "earth pass")
    roundtrip({"EVENT_PASSED_EARTHBADGE_CHECK"})

    local lorelei
    for _, room in ipairs(EndgameStory.story().elite_four) do
        if room.id == LORELEI then lorelei = room end
    end
    use("LoreleisRoom")
    place(4, 11)
    enter_room()
    check(session:questFlag("EVENT_STARTED_ELITE_4"), true, "league started")
    local talked, id, plan = talk_at(lorelei.x, lorelei.y, LORELEI)
    check(talked, true, "lorelei talk")
    check(plan.status, "trainer-battle", "lorelei battle")
    win(LORELEI)
    check(session:questFlag("EVENT_BEAT_LORELEIS_ROOM_TRAINER_0"), true, "lorelei beat")
    check(session:questFlag("EVENT_BEAT_BRUNOS_ROOM_TRAINER_0"), false, "bruno not yet")
    check(session:questFlag("EVENT_BEAT_AGATHAS_ROOM_TRAINER_0"), false, "agatha not yet")
    check(session:questFlag("EVENT_BEAT_LANCES_ROOM_TRAINER_0"), false, "lance not yet")
    roundtrip(
        {"EVENT_STARTED_ELITE_4", "EVENT_BEAT_LORELEIS_ROOM_TRAINER_0"},
        {"EVENT_BEAT_BRUNOS_ROOM_TRAINER_0", "EVENT_BEAT_AGATHAS_ROOM_TRAINER_0",
            "EVENT_BEAT_LANCES_ROOM_TRAINER_0"})

    local cleared = {
        "EVENT_BEAT_LORELEIS_ROOM_TRAINER_0", "EVENT_AUTOWALKED_INTO_LORELEIS_ROOM",
        "EVENT_BEAT_BRUNOS_ROOM_TRAINER_0", "EVENT_AUTOWALKED_INTO_BRUNOS_ROOM",
        "EVENT_BEAT_AGATHAS_ROOM_TRAINER_0", "EVENT_AUTOWALKED_INTO_AGATHAS_ROOM",
        "EVENT_BEAT_LANCES_ROOM_TRAINER_0", "EVENT_BEAT_LANCE", "EVENT_LANCES_ROOM_LOCK_DOOR",
        "EVENT_STARTED_ELITE_4",
    }
    local rooms = {LORELEI, "pokered:BRUNOS_ROOM:objects:1", "pokered:AGATHAS_ROOM:objects:1",
        "pokered:LANCES_ROOM:objects:1"}
    use("IndigoPlateauLobby")
    place(7, 6)
    for _, name in ipairs(cleared) do session:setQuestFlag(name, true) end
    for _, id in ipairs(rooms) do session:setTrainerDefeated(id, true) end
    enter_room()
    for _, name in ipairs(cleared) do
        check(session:questFlag(name), false, "lobby clears " .. name)
    end
    for _, id in ipairs(rooms) do
        check(session:trainerDefeated(id), false, "lobby clears " .. id)
    end
    roundtrip({}, cleared, rooms)

    use("ChampionsRoom")
    place(4, 2)
    session:setTrainerDefeated(CHAMP, true)
    id, plan = explore()
    check(id, "pokered:CHAMPIONS_ROOM:script:entrance", "champion entrance")
    id, plan = explore()
    check(id, CHAMP, "champion battle")
    check(plan.status, "trainer-battle", "champion status")
    win(CHAMP)
    check(session:questFlag("EVENT_BEAT_CHAMPION_RIVAL"), true, "champion beat")
    roundtrip({"EVENT_BEAT_CHAMPION_RIVAL"})
    print("league-flags ok")
elseif MODE == "loss" then
    beat_giovanni()
    check(session:questFlag("EVENT_2ND_ROUTE22_RIVAL_BATTLE"), true, "rival armed")
    check(session:questFlag("EVENT_ROUTE22_RIVAL_WANTS_BATTLE"), true, "rival wants battle")
    -- pokered data/trainers/parties.asm Rival2Data Route 22, trainers 10/11/12.
    local expected = {
        charmander = "pidgeot:47,rhyhorn:45,growlithe:45,exeggcute:47,alakazam:50,blastoise:53",
        squirtle = "pidgeot:47,rhyhorn:45,gyarados:45,growlithe:47,alakazam:50,venusaur:53",
        bulbasaur = "pidgeot:47,rhyhorn:45,exeggcute:45,gyarados:47,alakazam:50,charizard:53",
    }
    check(expected.charmander ~= expected.squirtle, true, "charmander party differs")
    check(expected.squirtle ~= expected.bulbasaur, true, "squirtle party differs")
    check(expected.bulbasaur ~= expected.charmander, true, "bulbasaur party differs")
    use("Route22")
    for _, name in ipairs({"charmander", "squirtle", "bulbasaur"}) do
        starter = name
        place(29, 4)
        local id, plan = explore()
        check(id, RIVAL, name .. " dispatch")
        check(plan.steps[#plan.steps].op, "trainer", name .. " battle")
        check(party_line(RIVAL), expected[name], name .. " party")
        local lost = later(RIVAL, {receipt = {won = false, payout = 0}})
        check(lost.status, "lost", name .. " loss")
        check(#lost.steps, 0, name .. " loss does not resume")
        local resumed = false
        for _, step in ipairs(lost.steps) do
            for _, label in ipairs(step.labels or {}) do
                if label == "_Route22Rival2VictoryText" then resumed = true end
            end
        end
        check(resumed, false, name .. " victory line stays off the map")
        check(session:questFlag("EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE"), false, name .. " beat stays clear")
        check(session:questFlag("EVENT_2ND_ROUTE22_RIVAL_BATTLE"), true, name .. " show flag stays")
        check(session:questFlag("EVENT_ROUTE22_RIVAL_WANTS_BATTLE"), true, name .. " want flag stays")
        check(session:trainerDefeated(RIVAL), false, name .. " rival is not beaten")
        dialogs = 0
        blackouts = 0
        fainted = true
        lead.hp = 0
        local previous = game.trainers
        game.trainers = {
            resolve = function()
                return true, {id = RIVAL, won = false, payout = 0}
            end,
            restoreReturnedTrainer = function() end,
        }
        local state = setmetatable({
            game = game, finished = false, trainerToken = {}, machine = machine,
            battle = {
                flushRewards = function() return true end,
                emittingEnd = true, outcome = "defeat", payDayCoins = 0,
                enemy = {hp = 1, resetStages = function() end},
            },
        }, BattleState)
        state:finish(false, "defeat")
        game.trainers = previous
        check(blackouts, 1, name .. " blacks out")
        check(game.lastBattleOutcome.blackout, true, name .. " blackout outcome")
        check(dialogs, 0, name .. " blackout skips the victory line")
        check(session:questFlag("EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE"), false, name .. " beat still clear")
        place(29, 5)
        id, plan = explore()
        check(id, RIVAL, name .. " rival returns")
        check(plan.steps[#plan.steps].op, "trainer", name .. " return battle")
        check(party_line(RIVAL), expected[name], name .. " party on return")
        check(session:questFlag("EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE"), false, name .. " still unbeaten")
    end
    print("route22-loss ok")
else
    error("unknown mode " .. tostring(MODE))
end
'''

class EndgameStoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.generated = build(POKERED)
        cls.story = json.loads(cls.generated['story.json'])

    def test_generated_story_matches_the_pinned_sources(self):
        for name, raw in self.generated.items():
            self.assertEqual((OUTPUT / name).read_bytes(), raw, name)
        gym = self.story['viridian_gym']
        leader = gym['leader']
        self.assertEqual(gym['required_mask'], 127)
        self.assertEqual((gym['trigger']['x'], gym['trigger']['y']), (32, 8))
        self.assertEqual((gym['door']['x'], gym['door']['y']), (32, 7))
        self.assertEqual(len(gym['arrows']), 12)
        self.assertEqual(gym['arrows'][0], {'x': 19, 'y': 11, 'steps': [{'direction': 'up', 'count': 9}]})
        self.assertEqual((leader['x'], leader['y'], leader['roster'], leader['item']), (2, 1, 3, 'tm27'))
        self.assertEqual(leader['party'][-1], {'species': 'rhydon', 'level': 50})
        self.assertEqual(leader['id'], 'pokered:VIRIDIAN_GYM:objects:1')
        self.assertEqual([guard['badge'] for guard in self.story['route23']['guards']], [
            'BADGE_EARTH', 'BADGE_VOLCANO', 'BADGE_MARSH', 'BADGE_SOUL',
            'BADGE_RAINBOW', 'BADGE_THUNDER', 'BADGE_CASCADE'])
        session = (ROOT / 'Source/domain/gameSession.lua').read_text()
        for flag in ('BADGE_MARSH', 'BADGE_VOLCANO', 'BADGE_EARTH'):
            self.assertIn(flag, session)
        self.assertEqual([guard['y'] for guard in self.story['route23']['guards']],
                         [35, 56, 85, 96, 105, 119, 136])
        switches = {(row['map'], row['x'], row['y'], row['block']['x'], row['block']['y'])
                    for row in self.story['victory_road']['switches']}
        self.assertEqual(switches, {
            ('VictoryRoad1F', 17, 13, 4, 6),
            ('VictoryRoad2F', 1, 16, 3, 4),
            ('VictoryRoad2F', 9, 16, 11, 7),
            ('VictoryRoad3F', 3, 5, 3, 5),
        })
        rooms = self.story['elite_four']
        self.assertEqual([row['map'] for row in rooms],
                         ['LoreleisRoom', 'BrunosRoom', 'AgathasRoom', 'LancesRoom'])
        self.assertEqual([row['party'][-1]['species'] for row in rooms],
                         ['lapras', 'machamp', 'gengar', 'dragonite'])
        self.assertEqual([row['party'][-1]['level'] for row in rooms], [56, 58, 60, 62])
        parties = self.story['champion']['parties_by_player_starter']
        self.assertEqual(parties['charmander']['party'][-1]['species'], 'blastoise')
        self.assertEqual(parties['squirtle']['party'][-1]['species'], 'venusaur')
        self.assertEqual(parties['bulbasaur']['party'][-1]['species'], 'charizard')
        rival = self.story['route22_rival']['parties_by_player_starter']['charmander']['party'][-1]
        self.assertEqual(rival, {'species': 'blastoise', 'level': 53})
        opening = self.story['hall_of_fame']['credits'][0]
        self.assertEqual(opening['lines'], ['#MON', 'BLUE VERSION STAFF'])
        self.assertEqual(opening['mon'], 'venusaur')
        self.assertEqual(opening['command'], 'CRED_TEXT_FADE_MON')
        closing = self.story['hall_of_fame']['credits'][-1]
        self.assertTrue(closing['end'])
        self.assertEqual(closing['command'], 'CRED_THE_END')
        self.assertEqual(closing['graphic'], 'gfx/credits/the_end.2bpp')
        self.assertEqual(self.story['hall_of_fame']['return_to'], 'title')
        self.assertFalse(self.story['hall_of_fame']['saves'])
        self.assertEqual(self.story['hall_of_fame']['timing']['preamble_frames'], [100, 128])
        self.assertEqual(self.story['hall_of_fame']['timing']['scroll_tiles'], [7, 20])
        self.assertEqual(self.story['hall_of_fame']['oak_id'], 'pokered:HALL_OF_FAME:objects:1')
        gate = self.story['route22_gate']
        self.assertEqual(gate['y_split'], 4)
        self.assertEqual((gate['north_map'], gate['south_map'], gate['badge']),
                         ('ROUTE_23', 'ROUTE_22', 'BADGE_BOULDER'))

    def test_decisions_follow_the_story(self):
        module = ROOT / 'Source/game/endgameStory.lua'
        probe = r'''
json = { decodeFile = function(path)
    if string.find(path, "visual.json", 1, true) then return visual end
    return story
end }
dofile("tools/tests/playdate_import_stub.lua")
dofile(module_path)
local function check(actual, expected, label)
    if actual ~= expected then
        error(label .. " got " .. tostring(actual) .. " expected " .. tostring(expected))
    end
end
local bits = {}
for index, name in ipairs(EndgameStory.story().badge_bits) do bits[name] = true end
check(EndgameStory.badgeValue(bits), 255, "all badges")
bits.BADGE_EARTH = nil
check(EndgameStory.badgeValue(bits), 127, "seven badges")
check(EndgameStory.gymDoor(bits), "open-and-set", "gym opens")
bits.BADGE_VOLCANO = nil
check(EndgameStory.gymDoor(bits), "locked", "volcano still required")
bits.BADGE_VOLCANO = true
bits[EndgameStory.story().viridian_gym.open_event] = true
check(EndgameStory.gymDoor(bits), "open", "gym stays open")
local guard, accepted = EndgameStory.route23Guard(10, 35, {})
check(accepted, false, "earth gate denies")
check(guard.badge, "BADGE_EARTH", "earth gate")
local accepted_guard, has_badge = EndgameStory.route23Guard(10, 35, {BADGE_EARTH = true})
check(has_badge, true, "earth gate accepts")
check(accepted_guard.badge, "BADGE_EARTH", "accepted gate")
check(EndgameStory.route23Guard(14, 35, {}), nil, "earth gate is west of x 14")
local denied = EndgameStory.plan(guard.id, {flags = {}})
check(denied.status, "denied", "denied plan")
check(denied.steps[2].direction, "down", "denied step")
local switch = EndgameStory.boulderSwitch("VictoryRoad1F", 17, 13)
check(switch.event, "EVENT_VICTORY_ROAD_1_BOULDER_ON_SWITCH", "first switch")
check(EndgameStory.boulderSwitch("VictoryRoad3F", 23, 15).hide_toggle,
    "TOGGLE_VICTORY_ROAD_3F_BOULDER", "third floor hole")
check(EndgameStory.route22Party("charmander").party[#EndgameStory.route22Party("charmander").party].species,
    "blastoise", "route 22 ace")
check(EndgameStory.championParty("bulbasaur").party[#EndgameStory.championParty("bulbasaur").party].species,
    "charizard", "champion ace")
local arrow = EndgameStory.plan("pokered:VIRIDIAN_GYM:script:arrow", {arrow_x = 19, arrow_y = 11})
check(arrow.steps[1].count, 8, "arrow split")
check(arrow.steps[2].count, 1, "arrow remainder")
check(arrow.steps[1].direction, "up", "arrow direction")
local credits = EndgameStory.credits()
check(credits[1].lines[2], "BLUE VERSION STAFF", "credits")
check(credits[1].command, "CRED_TEXT_FADE_MON", "opening command")
check(credits[#credits].graphic, "gfx/credits/the_end.2bpp", "the end")
dofile(credits_path)
local player = CreditsPlayer.start(credits, EndgameStory.creditTiming())
local frames = 0
while not player.done do
    CreditsPlayer.advance(player)
    frames = frames + 1
    if frames > 20000 then error("credits did not finish") end
end
check(player.return_to, "title", "credits return")
check(frames, expected_frames, "credits length")
local hall = EndgameStory.plan(EndgameStory.story().hall_of_fame.oak_id, {flags = {}})
check(hall.return_to, "title", "hall returns")
check(hall.saves, true, "hall saves")
check(hall.blackout.zone_id, "pokered:PALLET_TOWN", "pallet blackout")
check(hall.changes.flags.EVENT_LANCES_ROOM_LOCK_DOOR, false, "indigo lock resets")
check(hall.steps[#hall.steps].op, "credits", "hall credits")
check(hall.changes.flags.TOGGLE_CERULEAN_CAVE_GUY, true, "cave guy hides")
local badges = 0
for name in pairs(hall.changes.flags) do
    if string.find(name, "BADGE_", 1, true) then badges = badges + 1 end
end
check(badges, 0, "no badge write")
print("endgame-decisions ok")
'''
        timing = self.story['hall_of_fame']['timing']
        fade = timing['fade_steps'] * timing['fade_hold']
        scroll = sum(timing['scroll_tiles'])
        holds = timing['hold']
        expected = sum(timing['preamble_frames'])
        for frame in self.story['hall_of_fame']['credits']:
            command = frame['command']
            if command == 'CRED_TEXT_FADE_MON':
                expected += fade + holds[command] + scroll
            elif command == 'CRED_TEXT_MON':
                expected += holds[command] + scroll
            elif command == 'CRED_TEXT_FADE':
                expected += fade + holds[command]
            elif command == 'CRED_TEXT':
                expected += holds[command]
            elif command == 'CRED_THE_END':
                # scripts/HallOfFame.asm waits 600 DelayFrames after FadeInCredits.
                # DelayFrame is one 60Hz vblank. 600 * 30 // 60 is 300 Playdate ticks.
                expected += holds[command] + fade + 600 * 30 // 60
            else:
                self.fail(command)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'probe.lua'
            visual = json.loads((ROOT / 'Source/data/endgame/visual.json').read_text())
            path.write_text('story = ' + lua_literal(self.story) + '\nvisual = '
                            + lua_literal(visual) + '\nmodule_path = '
                            + json.dumps(str(module)) + '\ncredits_path = '
                            + json.dumps(str(ROOT / 'Source/game/creditsPlayer.lua'))
                            + '\nexpected_frames = ' + str(expected) + '\n' + probe)
            completed = subprocess.run([lua_binary(), str(path)], check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('endgame-decisions ok', completed.stdout)

    def test_power_plant_before_the_hall(self):
        """A pre-Hall player can fight Zapdos and take Carbos without the postgame chunk.

        The A press is KantoWorld.tryInteract. The cry confirm is the callback
        the scene stores. FieldBattle.startSourceEncounter and
        SourceEncounters.prepare/terminal are the real functions. Save and
        reload is the quest-flag and item snapshot those owners publish.
        """
        probe = r'''
playdate = { file = { run = function() end }, graphics = {} }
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
        if c == "-" or c:match("%d") then return parse_number() end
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
local function integer(n, low, high)
    return type(n) == "number" and n % 1 == 0 and n >= low and n <= high
end
local function primitive(value, visited)
    local kind = type(value)
    if kind == "boolean" or kind == "string" then return value end
    if kind == "number" then return value end
    assert(kind == "table" and getmetatable(value) == nil, "primitive table required")
    visited = visited or {}
    assert(not visited[value], "cyclic data")
    visited[value] = true
    local out = {}
    for key, item in pairs(value) do
        out[key] = primitive(item, visited)
    end
    visited[value] = nil
    return out
end
local function array(value, limit)
    if type(value) ~= "table" or getmetatable(value) ~= nil or #value > limit then return false end
    local count = 0
    for key in pairs(value) do
        if not integer(key, 1, #value) then return false end
        count = count + 1
    end
    return count == #value
end
Party = {}
Party._integer, Party._primitive, Party._array = integer, primitive, array
function Party._validPokemon(mon)
    return type(mon) == "table" and type(mon.is) == "function" and mon:is("Pokemon")
        and pokemonData[mon.species] ~= nil and mon.maxHP == 1 and mon.hp == 1
end
pokemonData = setmetatable({}, {__index = function() return true end})
Inventory = { MONEY_LIMIT = 999999 }
GameSession = { _copy = primitive, activeRNGSession = function() return session end }
dofile(ROOT .. "/tools/tests/playdate_import_stub.lua")
import "game/sourceEvents"
import "data/items"
import "domain/sourceEncounters"
import "game/fieldBattle"
import "world/sourceActors"
import "game/kantoWorld"
import "game/endgameStory"

local cries = {}
KantoAudio = {}
function KantoAudio.playCry(species)
    cries[#cries + 1] = species
    return true
end
RulesRNG = {}
function RulesRNG.snapshot() return { seed = 1 } end
function RulesRNG.new()
    return { restore = function() end, snapshot = function() return { seed = 1 } end }
end
Specimen = {}
function Specimen.create(species, level, kind)
    assert(kind == "wild", "wild specimen")
    local enemy = { species = species, level = level, maxHP = 1, hp = 1 }
    function enemy:is(name) return name == "Pokemon" end
    function enemy:isAlive() return self.hp > 0 end
    return enemy
end
HideoutTowerController = { advance = function() return false end }

local lead = { species = "pikachu", maxHP = 1, hp = 1 }
function lead:is(name) return name == "Pokemon" end
function lead:isAlive() return self.hp > 0 end
local party = {
    firstUsable = function() return 1 end,
    active = function() return lead end,
    get = function() return lead end,
}
session = { _flags = {}, _items = {}, _pending = nil, _receipt = nil }
function session:questFlag(id) return self._flags[id] == true end
function session:flags() return { quest = self._flags } end
function session:party() return party end
function session:inventory() return { quantity = function() return 0 end } end
function session:getIntro() return { stage = "done" } end
function session:introStage() return "done" end
function session:fieldWorldEpoch() return 1 end
function session:prepareSourceEncounter(request, location)
    if self._pending then return nil, "source-encounter-already-active" end
    local ok, prepared = pcall(SourceEncounters.prepare, self, request, location)
    if not ok then return nil, tostring(prepared) end
    self._pending = prepared
    return prepared.token, prepared.enemy
end
function session:sourceEncounterToken(enemy)
    local prepared = self._pending
    return prepared and prepared.enemy == enemy and prepared.token or nil
end
function session:cancelSourceEncounter() self._pending = nil end
function session:takeSourceReceipt(id)
    local receipt = self._receipt
    if not receipt or receipt.id ~= id then return nil end
    self._receipt = nil
    return receipt
end
function session:transact(expected, changes)
    for id, value in pairs(expected.flags or {}) do
        if self:questFlag(id) ~= value then return false, "stale-flag" end
    end
    for id, quantity in pairs(expected.items or {}) do
        if self._items[id] ~= quantity then return false, "stale-item" end
    end
    for id, value in pairs(changes.flags or {}) do self._flags[id] = value end
    for _, step in ipairs(changes.items or {}) do
        assert(step.op == "add", "item grant")
        self._items[step.id] = (self._items[step.id] or 0) + step.quantity
    end
    return true
end

local ZAPDOS = "pokered:POWER_PLANT:objects:9"
local VOLTORB = "pokered:POWER_PLANT:objects:1"
local CARBOS = "pokered:POWER_PLANT:objects:10"
local PLANT = "pokered:POWER_PLANT"

local function shown(id)
    local meta = EndgameStory.actorMetadata(id)
    for _, condition in ipairs(meta.visibility or {}) do
        if (session:questFlag(condition.id) == true) ~= condition.equals then return false end
    end
    return true
end
local function snapshot()
    return primitive({ flags = session._flags, items = session._items })
end
local function reload(blob)
    session._flags = primitive(blob.flags)
    session._items = primitive(blob.items)
    session._pending = nil
    session._receipt = nil
end
local function clear_progress()
    session._flags = {}
    session._items = {}
    session._pending = nil
    session._receipt = nil
    lead.hp = 1
end

if ORDER == "harness" then
    dofile(SOURCE .. "game/postgameStory.lua")
    PostgameStory.ensureRuntime()
end
EndgameStory.install()
if ORDER ~= "harness" then
    assert(PostgameStory == nil, "postgame chunk loaded before the Hall")
end

local started = nil
local event = { epoch = 0, active = false }
currentName = "overworld"
function event:valid() return self.active end
function event:isTop() return currentName == "event" end
function event:source(labels, callback)
    self.openedLabel = labels[1]
    self.onConfirm = callback
end
function event:advance()
    HideoutTowerController.advance(self)
end
function event:fail(reason) error(reason, 0) end
function event:finish()
    self.active = false
    currentName = "overworld"
end
function event:enter(id)
    self.epoch = self.epoch + 1
    self.active = true
    self.id = id
    self.session = session
    self.game = game
    self.player = game.player
    self.openedLabel = nil
    self.onConfirm = nil
    self.endgameScene = nil
    self.postgameScene = nil
    local observation = {
        flags = session._flags, items = session._items, intro = "done", trainers = {},
        can_add = { carbos = true, hpUp = true, rareCandy = true, tm25 = true, tm33 = true },
        source_receipt = session:takeSourceReceipt(id),
    }
    self.plan = SourceEvents.plan(id, observation)
    if self.plan.scene == "endgame" or self.plan.scene == "postgame" then
        assert(HideoutTowerController.advance(self) == true, "scene did not take the talk")
    elseif self.plan.expected then
        local ok, reason = session:transact(self.plan.expected, self.plan.changes)
        assert(ok, reason)
        self.granted = true
    end
    self.status = self.plan.status
end
local machine = {}
function machine:getCurrent() return currentName end
function machine:depth() return 1 end
function machine:get(name)
    if name == "event" then return event end
    if name == "battle" then return {} end
    if name == "overworld" then
        return { sub = { getCurrent = function() return "explore" end } }
    end
end
function machine:push(name, id)
    assert(currentName == "overworld" and name == "event", "push")
    currentName = "event"
    event:enter(id)
end
function machine:change(name, requested, enemy)
    assert(name == "battle", "battle")
    assert(requested == lead, "lead")
    currentName = "battle"
    started = { species = enemy.species, level = enemy.level }
end
currentZone = {
    stableID = PLANT, width = 50, height = 40,
    isSliceReady = function() return false end,
}
PCTerminals = { tryInteract = function() return false end }
local actor = { gridX = 4, gridY = 9, def = {}, faceTowards = function() end }
local player = { gridX = 4, gridY = 10, facing = "up", isMoving = false }
function player:getFacingTile()
    if self.facing == "up" then return self.gridX, self.gridY - 1 end
    if self.facing == "down" then return self.gridX, self.gridY + 1 end
    if self.facing == "left" then return self.gridX - 1, self.gridY end
    return self.gridX + 1, self.gridY
end
local npcManager = { motion = { requestInteraction = function() return false end } }
function npcManager:getNPCAt(x, y)
    if x == actor.gridX and y == actor.gridY then return actor end
end
game = {
    player = player, session = session, machine = machine, npcManager = npcManager,
    getPlayerPokemon = function() return lead end,
}

local function reset_battle()
    currentName = "overworld"
    started = nil
    cries = {}
    event.epoch = 0
    event.active = false
    event.onConfirm = nil
    event.openedLabel = nil
    event.plan = nil
    event.endgameScene = nil
    event.postgameScene = nil
    event.granted = nil
    event.status = nil
    session._pending = nil
    lead.hp = 1
end
local function press_a(ax, ay, id, x, y, facing)
    reset_battle()
    currentZone.stableID = PLANT
    actor.gridX, actor.gridY = ax, ay
    actor.def.source_event_id = id
    player.gridX, player.gridY, player.facing = x, y, facing
    return KantoWorld.tryInteract(game)
end
local function confirm()
    assert(type(event.onConfirm) == "function", "cry text was not opened")
    event.onConfirm()
end
local function finish_battle(kind)
    local prepared = assert(session._pending, "no pending encounter")
    local enemy = prepared.enemy
    local won = kind == "victory"
    if kind == "victory" then enemy.hp = 0 end
    if kind == "defeat" then lead.hp = 0 end
    local battle = {
        session = session, party = party, player = lead, enemy = enemy,
        emittingEnd = true, endEmitted = true, outcome = kind,
    }
    function battle:hasUsablePlayer() return kind ~= "defeat" end
    if kind == "caught" then
        local result = {}
        prepared.capture = { caught = true, enemy = enemy, result = result }
        battle.caughtPokemon = enemy
        battle.captureResult = result
    end
    prepared.phase = "active"
    prepared.battle = battle
    prepared.fieldEpoch = session:fieldWorldEpoch()
    local terminal = SourceEncounters.terminal(session, prepared, battle, won, kind)
    for flag, value in pairs(terminal.flags) do session._flags[flag] = value end
    if kind ~= "defeat" and terminal.completed then
        session._receipt = { id = prepared.id, zone_id = prepared.zone_id, confirmed = true,
            kind = kind, completed = true }
    end
    session._pending = nil
    return terminal
end

local function zapdos_battle()
    clear_progress()
    local talked = press_a(4, 9, ZAPDOS, 4, 10, "up")
    assert(talked == true, "zapdos talk")
    if event.openedLabel ~= "_PowerPlantZapdosBattleText" then
        local block = player.lastTraversalBlock
        error("zapdos text got " .. tostring(event.openedLabel)
            .. " block " .. tostring(block and block.kind)
            .. " id " .. tostring(block and block.id)
            .. " where " .. tostring(currentName))
    end
    assert(#cries == 1 and cries[1] == "zapdos", "zapdos cry")
    confirm()
    assert(started.species == "zapdos" and started.level == 50, "zapdos level 50")
end

zapdos_battle()
if ORDER ~= "harness" then
    local words = EndgameStory.text("_PowerPlantZapdosBattleText")
    assert(words.recipe[1].text == "Gyaoo!@", "zapdos words")
    local buzz = EndgameStory.text("_PowerPlantVoltorbBattleText")
    assert(buzz.recipe[1].text == "Bzzzt!", "voltorb words")
    for _, kind in ipairs({ "victory", "caught", "run" }) do
        zapdos_battle()
        local terminal = finish_battle(kind)
        assert(terminal.completed == true, kind .. " completes")
        assert(session:questFlag("EVENT_BEAT_ZAPDOS") == true, kind .. " sets the flag")
        assert(shown(ZAPDOS) == false, kind .. " hides zapdos")
        local saved = snapshot()
        clear_progress()
        assert(session:questFlag("EVENT_BEAT_ZAPDOS") == false, "cleared")
        reload(saved)
        assert(session:questFlag("EVENT_BEAT_ZAPDOS") == true, kind .. " survives reload")
        assert(shown(ZAPDOS) == false, kind .. " stays hidden")
        assert(press_a(4, 9, ZAPDOS, 4, 10, "up") == true, "talk after " .. kind)
        assert(started == nil, kind .. " does not battle again")
    end
    zapdos_battle()
    local lost = finish_battle("defeat")
    assert(lost.completed == false, "loss does not complete")
    assert(session:questFlag("EVENT_BEAT_ZAPDOS") == false, "loss does not set the flag")
    assert(shown(ZAPDOS) == true, "loss leaves zapdos")
    local savedLoss = snapshot()
    clear_progress()
    reload(savedLoss)
    assert(session:questFlag("EVENT_BEAT_ZAPDOS") == false, "loss survives reload")
    assert(shown(ZAPDOS) == true, "zapdos remains after reload")

    clear_progress()
    assert(press_a(9, 20, VOLTORB, 9, 21, "up") == true, "voltorb talk")
    assert(event.openedLabel == "_PowerPlantVoltorbBattleText", "voltorb text")
    assert(#cries == 0, "disguised voltorb does not cry")
    confirm()
    assert(started.species == "voltorb" and started.level == 40, "voltorb level 40")

    clear_progress()
    assert(press_a(7, 25, CARBOS, 7, 26, "up") == true, "carbos talk")
    assert(event.granted == true, "carbos granted")
    assert(session._items.carbos == 1, "one carbos")
    assert(session:questFlag("PICKUP:" .. CARBOS) == true, "carbos flag")
    local savedItem = snapshot()
    clear_progress()
    reload(savedItem)
    assert(session._items.carbos == 1, "carbos survives reload")
    assert(session:questFlag("PICKUP:" .. CARBOS) == true, "carbos flag survives reload")
    assert(press_a(7, 25, CARBOS, 7, 26, "up") == true, "carbos again")
    assert(event.granted ~= true, "carbos is not granted twice")
    assert(session._items.carbos == 1, "carbos stays one")

    local ids = {}
    for index = 1, 14 do ids[index] = "pokered:POWER_PLANT:objects:" .. index end
    local handlers = {}
    local contents = {}
    for _, id in ipairs(ids) do
        assert(SourceEvents.has(id), "missing " .. id)
        handlers[id] = SourceEventHandlers[id]
        contents[id] = SourceEvents.descriptor(id).content
    end
    dofile(SOURCE .. "game/postgameStory.lua")
    PostgameStory.ensureRuntime()
    PostgameStory.ensureRuntime()
    for _, id in ipairs(ids) do
        assert(SourceEvents.has(id), "dropped " .. id)
        assert(SourceEvents.descriptor(id).content == contents[id], "reregistered " .. id)
        assert(SourceEventHandlers[id] == handlers[id], "handler replaced " .. id)
    end
    zapdos_battle()
    clear_progress()
    assert(press_a(9, 20, VOLTORB, 9, 21, "up") == true, "voltorb after postgame")
    confirm()
    assert(started.species == "voltorb" and started.level == 40, "voltorb still 40")
    clear_progress()
    assert(press_a(7, 25, CARBOS, 7, 26, "up") == true, "carbos after postgame")
    assert(session._items.carbos == 1, "carbos still once")
end
print("power-plant-" .. ORDER .. " ok")
'''
        def run(order):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'probe.lua'
                path.write_text('ROOT = ' + json.dumps(str(ROOT)) + '\nORDER = '
                                + json.dumps(order) + '\n' + probe)
                return subprocess.run([lua_binary(), str(path)], cwd=ROOT, check=False,
                                      capture_output=True, text=True)

        pre_hall = run('pre-hall')
        self.assertEqual(pre_hall.returncode, 0, pre_hall.stderr or pre_hall.stdout)
        self.assertIn('power-plant-pre-hall ok', pre_hall.stdout)
        harness = run('harness')
        self.assertEqual(harness.returncode, 0, harness.stderr or harness.stdout)
        self.assertIn('power-plant-harness ok', harness.stdout)



    def test_league_behavior_through_dispatch(self):
        """Giovanni, the Route 22 rival, the plateau guards, the Elite Four, the Champion, and the Hall.

        Explore is SourceEvents.worldHook. A talk is KantoWorld.tryInteract.
        The battle receipt is SourceEvents.plan after the victory flag write.
        The Hall loads the postgame chunk only when Oak is reached.
        """
        probe = r'''
-- League behavior through the real dispatch. ROOT is set by the runner.
playdate = { file = {}, graphics = {} }
local runs = {}
function playdate.file.run(path)
    runs[#runs + 1] = path
    if path == "game/postgameStory" then
        dofile(ROOT .. "/Source/game/postgameStory.lua")
    end
end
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
        if c == "-" or c:match("%d") then return parse_number() end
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
local function integer(n, low, high)
    return type(n) == "number" and n % 1 == 0 and n >= low and n <= high
end
local function primitive(value, visited)
    local kind = type(value)
    if kind == "boolean" or kind == "string" or kind == "number" then return value end
    assert(kind == "table" and getmetatable(value) == nil, "primitive table required")
    visited = visited or {}
    assert(not visited[value], "cyclic data")
    visited[value] = true
    local out = {}
    for key, item in pairs(value) do
        out[key] = primitive(item, visited)
    end
    visited[value] = nil
    return out
end
local function array(value, limit)
    if type(value) ~= "table" or getmetatable(value) ~= nil or #value > limit then return false end
    local count = 0
    for key in pairs(value) do
        if not integer(key, 1, #value) then return false end
        count = count + 1
    end
    return count == #value
end
Party = {}
Party._integer, Party._primitive, Party._array = integer, primitive, array
function Party._validPokemon() return false end
pokemonData = setmetatable({}, {__index = function() return true end})
Inventory = { MONEY_LIMIT = 999999 }
local starter = "charmander"
session = { _flags = {}, _items = {}, _trainers = {}, _can_add = { tm27 = true } }
function session:questFlag(id) return self._flags[id] == true end
function session:setQuestFlag(id, value) self._flags[id] = value == true end
function session:flags() return { quest = self._flags } end
function session:trainerDefeated(id) return self._trainers[id] == true end
function session:setTrainerDefeated(id, value) self._trainers[id] = value == true end
function session:hasBadge(name)
    if name == "boulder" then return self:questFlag("BADGE_BOULDER") end
    return false
end
function session:getIntro() return { stage = "done", starter = starter } end
function session:introStage() return "done" end
function session:transact(expected, changes)
    for id, value in pairs(expected.flags or {}) do
        if self:questFlag(id) ~= value then return false, "stale-flag " .. tostring(id) end
    end
    for id, quantity in pairs(expected.items or {}) do
        if (self._items[id] or 0) ~= quantity then return false, "stale-item " .. tostring(id) end
    end
    for id, value in pairs(expected.trainers or {}) do
        if self:trainerDefeated(id) ~= value then return false, "stale-trainer " .. tostring(id) end
    end
    for id, value in pairs(changes.flags or {}) do self._flags[id] = value end
    for _, step in ipairs(changes.items or {}) do
        assert(step.op == "add", "item grant")
        self._items[step.id] = (self._items[step.id] or 0) + step.quantity
    end
    for id, value in pairs(changes.trainers or {}) do self._trainers[id] = value end
    return true
end
local hallMon = { species = "pikachu", level = 42, name = "SPARK" }
local party = {}
function party:count() return 1 end
function party:get(index)
    assert(index == 1, "hall party index")
    return hallMon
end
function session:party() return party end
GameSession = { _copy = primitive, activeRNGSession = function() return session end }
ShippedDataPolicy = {
    immutableContent = function() return false end,
    regionDeclarations = function() return false end,
    maps = function() return false end,
}
dofile(ROOT .. "/tools/tests/playdate_import_stub.lua")
import "game/sourceEvents"
import "world/sourceMaps"
import "world/sourceActors"
import "game/kantoWorld"
import "game/endgameStory"
import "data/ceruleanContent"
import "game/ceruleanRoutes"
-- Host Lua rejects the compound assignments in lib/oop.lua. TrainerEvents only
-- needs Class() to build one instance and call definition().
function Class(name)
    local cls = {}
    cls.__index = cls
    cls.__name = name
    setmetatable(cls, {__call = function(_, ...)
        local instance = setmetatable({}, cls)
        if instance.init then instance:init(...) end
        return instance
    end})
    _G[name] = cls
    return cls
end
import "game/trainerEvents"

local function check(actual, expected, label)
    if actual ~= expected then
        error(label .. " got " .. tostring(actual) .. " expected " .. tostring(expected), 0)
    end
end
local function has_label(plan, label)
    for _, step in ipairs(plan.steps or {}) do
        for _, page in ipairs(step.labels or {}) do
            if page == label then return true end
        end
    end
    return false
end
local function move_npc_count(plan)
    local total = 0
    for _, step in ipairs(plan.steps) do
        if step.op == "move-npc" then total = total + step.count end
    end
    return total
end
local function grants_item(plan, item)
    for _, step in ipairs((plan.changes and plan.changes.items) or {}) do
        if step.op == "add" and step.id == item then return true end
    end
    return false
end

EndgameStory.install()
assert(PostgameStory == nil, "postgame chunk loaded before the Hall")
local THIEF = "pokered:CERULEAN_CITY:objects:2"
local NUGGET = "pokered:ROUTE_24:objects:1"
if not SourceEvents.trainerDefinition(THIEF) then
    local function rocket(id, species, level, payout)
        return {id = id, map_id = "pokered:" .. id:match("^pokered:([^:]+):"), name = "ROCKET",
            sprite_source = "SPRITE_ROCKET", sight_range_cells = 0, talk_only = true,
            party = {{species = species, level = level}}, payout = payout}
    end
    SourceEvents.registerTrainerSource("league-probe-rockets", function()
        return {
            [THIEF] = rocket(THIEF, "machop", 17, 510),
            [NUGGET] = rocket(NUGGET, "ekans", 15, 450),
        }
    end)
end
CeruleanRoutes.install({reconcileActors = function() end})
-- kantoScenes.lua registers this explore callback. The probe does not load
-- that module; the callback and SourceEvents.worldHook are the real entry.
SourceEvents.registerWorldHooks(CeruleanRoutes.ROUTE, {explore = CeruleanRoutes.check})

local GIOVANNI = "pokered:VIRIDIAN_GYM:objects:1"
local RIVAL = "pokered:ROUTE_22:objects:2"
local FIRST = "pokered:ROUTE_22:objects:1"
session:setTrainerDefeated(FIRST, true)

currentName = "overworld"
local event = {}
local machine = {}
function machine:getCurrent() return currentName end
function machine:depth() return 1 end
function machine:get(name)
    if name == "event" then return event end
    if name == "overworld" then
        return { sub = { getCurrent = function() return "explore" end } }
    end
    return {}
end
function machine:push(name, id, options)
    assert(currentName == "overworld" and name == "event", "push " .. tostring(name))
    currentName = "event"
    event.id = id
    event.options = options
    local trainers = {}
    if session:trainerDefeated(id) then trainers[id] = true end
    event.plan = SourceEvents.plan(id, {
        flags = session._flags, items = session._items, intro = "done", trainers = trainers,
        can_add = session._can_add, starter = starter, mode = options and options.mode,
    })
end
currentZone = { isSliceReady = function() return false end }
PCTerminals = { tryInteract = function() return false end }
local actor = { def = {}, faceTowards = function() end }
local player = { facing = "up", isMoving = false }
function player:getFacingTile()
    if self.facing == "up" then return self.gridX, self.gridY - 1 end
    if self.facing == "down" then return self.gridX, self.gridY + 1 end
    if self.facing == "left" then return self.gridX - 1, self.gridY end
    return self.gridX + 1, self.gridY
end
local npcManager = { npcs = { actor }, motion = { requestInteraction = function() return false end } }
function npcManager:getNPCAt(x, y)
    if x == actor.gridX and y == actor.gridY then return actor end
end
local game = { player = player, session = session, machine = machine, npcManager = npcManager }
local trainers = TrainerEvents(game)

local function use(name)
    local entry = SourceMaps.entry(name)
    currentZone.stableID = entry.id
    currentZone.width = entry.width
    currentZone.height = entry.height
    currentZone.padding = entry.padding
    local rows = {}
    for y = 1, entry.height do
        local row = {}
        for x = 1, entry.width do row[x] = 0 end
        rows[y] = row
    end
    currentZone.collision = rows
    return entry
end
local function place(sourceX, sourceY)
    player.gridX = sourceX + currentZone.padding
    player.gridY = sourceY
    player.isMoving = false
    player.facing = "up"
    currentName = "overworld"
    event.plan = nil
    event.id = nil
    event.options = nil
end
local function solid(x, y)
    local row = currentZone.collision[y + 1]
    return row and row[x + 1]
end
local function explore()
    currentName = "overworld"
    player.isMoving = false
    event.plan, event.id, event.options = nil, nil, nil
    SourceEvents.worldHook("explore", game)
    return event.id, event.plan, event.options
end
local function enter_room()
    currentName = "overworld"
    SourceEvents.worldHook("onEnter", game)
end
local function talk_at(sourceX, sourceY, id)
    actor.gridX = sourceX + currentZone.padding
    actor.gridY = sourceY
    actor.def.source_event_id = id
    player.gridX = actor.gridX
    player.gridY = actor.gridY + 1
    player.facing = "up"
    player.isMoving = false
    currentName = "overworld"
    event.plan, event.id = nil, nil
    local talked = KantoWorld.tryInteract(game)
    return talked, event.id, event.plan
end
local function later(id, extra)
    local trainersSeen = {}
    if session:trainerDefeated(id) then trainersSeen[id] = true end
    local observation = {
        flags = session._flags, items = session._items, intro = "done", trainers = trainersSeen,
        can_add = session._can_add, starter = starter,
    }
    if extra then
        for key, value in pairs(extra) do observation[key] = value end
    end
    return SourceEvents.plan(id, observation)
end
local function win(id)
    local expected = {flags = {}, items = {}, trainers = {[id] = session:trainerDefeated(id)}}
    local changes = {flags = {}, items = {}, trainers = {[id] = true}}
    SourceEvents.victoryChanges(id, session, expected, changes)
    local ok, reason = session:transact(expected, changes)
    assert(ok, reason or "victory transact")
end
local function ace_of(id)
    local row = trainers:definition(id)
    return row.party[#row.party], row.payout
end

use("ViridianGym")
local talked, id, plan = talk_at(2, 1, GIOVANNI)
check(talked, true, "giovanni talk")
check(id, GIOVANNI, "giovanni dispatch")
check(plan.status, "trainer-battle", "giovanni battle")
local step = plan.steps[#plan.steps]
check(step.op, "trainer", "giovanni step")
check(step.mode, "talk", "giovanni talks")
local ace, payout = ace_of(GIOVANNI)
check(ace.species, "rhydon", "giovanni ace")
check(ace.level, 50, "giovanni level")
check(payout, 4950, "giovanni payout")
local lost = later(GIOVANNI, {receipt = {won = false, payout = 0}})
check(lost.status, "lost", "giovanni loss")
check(session:questFlag("BADGE_EARTH"), false, "loss keeps the earth badge")
check(session:questFlag("EVENT_2ND_ROUTE22_RIVAL_BATTLE"), false, "loss keeps the route 22 battle")
check(session:questFlag("EVENT_ROUTE22_RIVAL_WANTS_BATTLE"), false, "loss keeps the route 22 want")
win(GIOVANNI)
check(session:questFlag("EVENT_BEAT_VIRIDIAN_GYM_GIOVANNI"), true, "giovanni beat")
check(session:questFlag("BADGE_EARTH"), true, "earth badge")
check(session:questFlag("EVENT_2ND_ROUTE22_RIVAL_BATTLE"), true, "route 22 battle armed")
check(session:questFlag("EVENT_ROUTE22_RIVAL_WANTS_BATTLE"), true, "route 22 rival wants battle")
check(session:trainerDefeated(GIOVANNI), true, "giovanni bit")
for _, row in ipairs(EndgameStory.story().viridian_gym.trainers) do
    check(session:trainerDefeated(row.id), true, "gym trainer cleared " .. row.id)
end
session._can_add.tm27 = false
local full = later(GIOVANNI, {receipt = {won = true, payout = 4950}})
check(full.status ~= "bag-full", true, "full bag is not bag-full")
check(grants_item(full, "tm27"), false, "full bag does not grant tm27")
check(has_label(full, "_ViridianGymGiovanniTM27NoRoomText"), true, "no room text")
check(session:questFlag("EVENT_GOT_TM27"), false, "full bag skips the tm flag")
check(session._items.tm27, nil, "full bag skips the item")
session._can_add.tm27 = true
local reward = later(GIOVANNI)
check(grants_item(reward, "tm27"), true, "tm27 grant")
local took, why = session:transact(reward.expected, reward.changes)
assert(took, why or "tm27 transact")
check(session._items.tm27, 1, "one tm27")
check(session:questFlag("EVENT_GOT_TM27"), true, "tm27 flag")
local again = later(GIOVANNI)
check(grants_item(again, "tm27"), false, "tm27 once")
check(session._items.tm27, 1, "tm27 stays one")

use("Route22")
place(29, 4)
id, plan = explore()
check(id, RIVAL, "upper route 22 rival")
check(move_npc_count(plan), 3, "upper rival walks three")
check(plan.steps[#plan.steps].op, "trainer", "upper rival battle")
check(plan.steps[#plan.steps].mode, "script", "upper rival script")
place(29, 5)
id, plan = explore()
check(id, RIVAL, "lower route 22 rival")
check(move_npc_count(plan), 4, "lower rival walks four")
local routeAces = {charmander = "blastoise", squirtle = "venusaur", bulbasaur = "charizard"}
for name, species in pairs(routeAces) do
    starter = name
    local rivalAce = ace_of(RIVAL)
    check(rivalAce.species, species, "route 22 " .. name)
    check(rivalAce.level, 53, "route 22 level " .. name)
end
starter = "charmander"
win(RIVAL)
check(session:questFlag("EVENT_BEAT_ROUTE22_RIVAL_2ND_BATTLE"), true, "second rival beat")
check(session:questFlag("EVENT_2ND_ROUTE22_RIVAL_BATTLE"), false, "second rival clears the show flag")
check(session:questFlag("EVENT_ROUTE22_RIVAL_WANTS_BATTLE"), false, "second rival clears the want flag")
place(29, 4)
id = explore()
check(id, nil, "second rival stays beaten")

use("Route22Gate")
place(4, 2)
id, plan = explore()
check(id, "pokered:ROUTE_22_GATE:objects:1", "gate dispatch")
check(plan.status, "denied", "gate denies without the boulder badge")
check(plan.steps[#plan.steps].op, "move", "gate turns the player")
check(plan.steps[#plan.steps].direction, "down", "gate steps down")
session:setQuestFlag("BADGE_BOULDER", true)
place(5, 2)
id, plan = explore()
check(plan.status, "ready", "gate accepts the boulder badge")
check(plan.steps[#plan.steps].op, "dialog", "gate lets the player through")
id = explore()
check(id, nil, "gate does not ask twice")

local guardAces = {
    {y = 35, badge = "BADGE_EARTH", name = "EARTHBADGE", passed = "EVENT_PASSED_EARTHBADGE_CHECK"},
    {y = 56, badge = "BADGE_VOLCANO", name = "VOLCANOBADGE", passed = "EVENT_PASSED_VOLCANOBADGE_CHECK"},
    {y = 85, badge = "BADGE_MARSH", name = "MARSHBADGE", passed = "EVENT_PASSED_MARSHBADGE_CHECK"},
    {y = 96, badge = "BADGE_SOUL", name = "SOULBADGE", passed = "EVENT_PASSED_SOULBADGE_CHECK"},
    {y = 105, badge = "BADGE_RAINBOW", name = "RAINBOWBADGE", passed = "EVENT_PASSED_RAINBOWBADGE_CHECK"},
    {y = 119, badge = "BADGE_THUNDER", name = "THUNDERBADGE", passed = "EVENT_PASSED_THUNDERBADGE_CHECK"},
    {y = 136, badge = "BADGE_CASCADE", name = "CASCADEBADGE", passed = "EVENT_PASSED_CASCADEBADGE_CHECK"},
}
use("Route23")
place(14, 35)
id = explore()
check(id, nil, "earth check starts west of x 14")
for _, guard in ipairs(guardAces) do
    session:setQuestFlag(guard.badge, false)
    place(10, guard.y)
    id, plan = explore()
    check(plan.status, "denied", guard.badge .. " denies")
    check(plan.ram.wNameBuffer, guard.name, guard.badge .. " name")
    check(plan.steps[#plan.steps].direction, "down", guard.badge .. " steps down")
    session:setQuestFlag(guard.badge, true)
    place(10, guard.y)
    id, plan = explore()
    check(plan.status, "ready", guard.badge .. " accepts")
    check(plan.changes.flags[guard.passed], true, guard.badge .. " pass flag")
    local ok, reason = session:transact(plan.expected, plan.changes)
    assert(ok, reason or guard.badge)
    place(10, guard.y)
    id = explore()
    check(id, nil, guard.badge .. " stays passed")
end

local function door_locked(block, padding, want)
    for dy = 0, 1 do
        for dx = 0, 1 do
            local x = block.x * 2 + dx + padding
            local y = block.y * 2 + dy
            check(solid(x, y), want, "door " .. x .. "," .. y)
        end
    end
end
local roomAces = {
    ["pokered:LORELEIS_ROOM:objects:1"] = {species = "lapras", level = 56},
    ["pokered:BRUNOS_ROOM:objects:1"] = {species = "machamp", level = 58},
    ["pokered:AGATHAS_ROOM:objects:1"] = {species = "gengar", level = 60},
    ["pokered:LANCES_ROOM:objects:1"] = {species = "dragonite", level = 62},
}
for _, room in ipairs(EndgameStory.story().elite_four) do
    if room.entrance then
        use(room.map)
        place(4, 11)
        enter_room()
        if room.map == "LoreleisRoom" then
            check(session:questFlag("EVENT_STARTED_ELITE_4"), true, "lorelei starts the league")
        end
        door_locked(room.exit_block, currentZone.padding, 1)
        -- Only Lorelei clears a stale trainer bit on entry. Bruno and Agatha
        -- wait for the lobby reset, which clears every elite trainer bit.
        if room.map == "LoreleisRoom" then
            session:setTrainerDefeated(room.id, true)
            enter_room()
            check(session:trainerDefeated(room.id), false, room.map .. " clears a stale bit")
        end
        local script = room.id:gsub(":objects:%d+$", ":script:entrance")
        id, plan = explore()
        check(id, script, room.map .. " autowalk")
        check(session:questFlag(room.autowalk_event), true, room.map .. " walked")
        check(move_npc_count(plan) + (function()
            local total = 0
            for _, step in ipairs(plan.steps) do
                if step.op == "move" then total = total + step.count end
            end
            return total
        end)(), 6, room.map .. " walks six")
        check(has_label(plan, room.dont_run_text), false, room.map .. " walk is not the dont-run line")
        local battleAce = ace_of(room.id)
        check(battleAce.species, roomAces[room.id].species, room.map .. " ace")
        check(battleAce.level, roomAces[room.id].level, room.map .. " level")
        talked, id, plan = talk_at(room.x, room.y, room.id)
        check(talked, true, room.map .. " talk")
        check(plan.status, "trainer-battle", room.map .. " battle")
        session:setQuestFlag(room.flag, true)
        enter_room()
        door_locked(room.exit_block, currentZone.padding, 0)
        place(4, 11)
        id, plan = explore()
        check(id, script, room.map .. " dont-run dispatch")
        check(has_label(plan, room.dont_run_text), true, room.map .. " dont-run")
        check(plan.steps[#plan.steps].direction, "up", room.map .. " steps back in")
    end
end

use("LancesRoom")
place(5, 11)
id = explore()
check(id, nil, "lance lock does not start the battle")
check(session:questFlag("EVENT_LANCES_ROOM_LOCK_DOOR"), true, "lance locks the door")
for _, block in ipairs(EndgameStory.story().elite_four[4].entrance_blocks) do
    door_locked(block, 0, 1)
end
place(24, 16)
id, plan = explore()
check(id, "pokered:LANCES_ROOM:script:entrance", "lance walk")
check(plan.simulated, true, "lance walk is simulated")
local walked = 0
for _, step in ipairs(plan.steps) do
    if step.op == "move" then walked = walked + step.count end
end
check(walked, 37, "lance corridor")
local lance = EndgameStory.story().elite_four[4]
talked, id, plan = talk_at(lance.x, lance.y, lance.id)
check(plan.status, "trainer-battle", "lance battle")
check(plan.steps[#plan.steps].mode, "talk", "lance talk")
local lanceAce = ace_of(lance.id)
check(lanceAce.species, "dragonite", "lance ace")
check(lanceAce.level, 62, "lance level")
session:setQuestFlag(lance.flag, true)
session:setQuestFlag("EVENT_BEAT_LANCE", true)
enter_room()
check(session:questFlag("EVENT_LANCES_ROOM_LOCK_DOOR"), true, "beating lance leaves the lock")
for _, block in ipairs(lance.entrance_blocks) do
    door_locked(block, 0, 1)
end

use("IndigoPlateauLobby")
place(7, 6)
for _, name in ipairs(EndgameStory.indigoReset()) do
    session:setQuestFlag(name, true)
end
session:setQuestFlag("EVENT_STARTED_ELITE_4", true)
for _, room in ipairs(EndgameStory.story().elite_four) do
    session:setTrainerDefeated(room.id, true)
end
enter_room()
check(session:questFlag("EVENT_STARTED_ELITE_4"), false, "lobby clears the league start")
for _, name in ipairs(EndgameStory.indigoReset()) do
    check(session:questFlag(name), false, "lobby resets " .. name)
end
for _, room in ipairs(EndgameStory.story().elite_four) do
    check(session:trainerDefeated(room.id), false, "lobby clears " .. room.id)
end

local champAces = {charmander = "blastoise", squirtle = "venusaur", bulbasaur = "charizard"}
local champLevels = {charmander = 65, squirtle = 65, bulbasaur = 65}
local CHAMP = "pokered:CHAMPIONS_ROOM:objects:1"
use("ChampionsRoom")
place(4, 2)
session:setTrainerDefeated(CHAMP, true)
check(session:questFlag("EVENT_BEAT_CHAMPION_RIVAL"), false, "champion flag starts clear")
id, plan = explore()
check(session:trainerDefeated(CHAMP), false, "champion bit clears for the rematch")
check(id, "pokered:CHAMPIONS_ROOM:script:entrance", "oak has not walked yet")
check(plan.steps[1].direction, "up", "champion entrance")
id, plan, options = explore()
check(id, CHAMP, "champion battle dispatch")
check(options.mode, "script", "champion script")
check(plan.status, "trainer-battle", "champion battle")
for name, species in pairs(champAces) do
    starter = name
    local champAce = ace_of(CHAMP)
    check(champAce.species, species, "champion " .. name)
    check(champAce.level, champLevels[name], "champion level " .. name)
end
starter = "charmander"
win(CHAMP)
local won = later(CHAMP, {receipt = {won = true, payout = 6435}})
check(won.oakWalk, true, "oak walks")
check(won.simulated, true, "oak walk is simulated")
check(won.showOak, "TOGGLE_CHAMPIONS_ROOM_OAK", "oak appears")
check(won.follow[1].direction, "up", "oak follow up")
check(won.follow[1].count, 4, "oak follow four")
check(won.follow[2].direction, "left", "oak follow left")
check(won.follow[2].count, 1, "oak follow one")
check(won.steps[#won.steps].op, "warp", "oak warps")
check(won.steps[#won.steps].to, "kanto_hall_of_fame", "hall warp")
check(won.steps[#won.steps].toX, 5, "hall warp x")
check(won.steps[#won.steps].toY, 7, "hall warp y")
check(won.steps[#won.steps].facing, "up", "hall warp facing")
check(won.ram.wNameBuffer, "CHARMANDER", "oak names the starter")
local defeated = later(CHAMP, {receipt = {won = false, payout = 0}})
check(defeated.oakWalk, nil, "a loss does not walk oak")
check(defeated.status, "lost", "champion loss")

assert(PostgameStory == nil, "hall is the first postgame load")
use("HallOfFame")
place(4, 2)
check(session:questFlag("TOGGLE_CERULEAN_CAVE_GUY"), false, "hall hide starts clear")
id, plan = explore()
check(id, "pokered:HALL_OF_FAME:objects:1", "hall oak")
check(plan.saves, true, "hall saves")
check(plan.return_to, "title", "hall returns to the title")
check(plan.record[1].species, "pikachu", "hall record species")
check(plan.record[1].level, 42, "hall record level")
check(plan.record[1].name, "SPARK", "hall record name")
check(plan.blackout.zone_id, "pokered:PALLET_TOWN", "hall blackout")
check(plan.blackout.x, 3, "hall blackout x")
check(plan.blackout.y, 17, "hall blackout y")
check(plan.continue_at.zone_id, "pokered:PALLET_TOWN", "continue zone")
check(plan.continue_at.x, 5, "continue x")
check(plan.continue_at.y, 6, "continue y")
check(plan.continue_at.facing, "down", "continue facing")
local credits = false
for _, step in ipairs(plan.steps) do
    if step.op == "credits" then credits = true end
end
check(credits, true, "hall credits")
local spawn = PostgameStory.continueDecision({zone_id = "pokered:HALL_OF_FAME"}, 1)
check(spawn.x, 5, "continue decision x")
check(spawn.y, 6, "continue decision y")
check(spawn.zone_id, "pokered:PALLET_TOWN", "continue decision zone")
check(PostgameStory.continueDecision({zone_id = "pokered:PALLET_TOWN"}, 1), nil, "pallet is not a hall continue")
local loadedPostgame = false
for _, path in ipairs(runs) do
    if path == "game/postgameStory" then loadedPostgame = true end
    check(path == "game/creditsDraw", false, "credits stay unloaded")
end
check(loadedPostgame, true, "hall loads the postgame chunk")
print("league-behavior ok")
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'probe.lua'
            path.write_text('ROOT = ' + json.dumps(str(ROOT)) + '\n' + probe)
            completed = subprocess.run(
                [lua_binary(), str(path)], cwd=ROOT, check=False,
                capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('league-behavior ok', completed.stdout)


    def _run_followup(self, script, mode, marker):
        with tempfile.TemporaryDirectory(dir="/var/tmp") as directory:
            path = Path(directory) / "probe.lua"
            path.write_text("ROOT = " + json.dumps(str(ROOT)) + "\nMODE = "
                            + json.dumps(mode) + "\n" + script)
            completed = subprocess.run(
                [lua_binary(), str(path)], cwd=ROOT, check=False,
                capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn(marker, completed.stdout)

    def test_league_flags_survive_save_and_reload(self):
        """Route 22 after Giovanni, one Route 23 guard, partial Elite Four, the lobby, the Champion.

        Explore and talk are the real dispatch. Reload restores the quest flags
        and trainer bits from that snapshot. It is not a save file or Continue.
        """
        self._run_followup(LEAGUE_FOLLOWUP, "flags", "league-flags ok")

    def test_power_plant_items_grant_once_and_survive_a_full_bag(self):
        """HP Up, Rare Candy, TM25, and TM33 are granted once and stay taken.

        A full bag keeps the stack and leaves the ball. The A press is
        KantoWorld.tryInteract. Reload is the item snapshot.
        """
        self._run_followup(PLANT_FOLLOWUP, "items", "power-plant-items ok")

    def test_power_plant_registration_survives_postgame_release(self):
        """Every Power Plant static and item still works after the postgame tables drop.

        PostgameStory.releaseContinueData clears the postgame cache. The boot
        registration stays the only handler.
        """
        self._run_followup(PLANT_FOLLOWUP, "release", "power-plant-release ok")

    def test_power_plant_statics_survive_each_outcome(self):
        """The seven Power Plant statics other than Zapdos and Voltorb objects:1.

        A press is KantoWorld.tryInteract. Win, catch, run, and loss go through
        SourceEncounters.terminal. Reload is the quest-flag snapshot. The battle
        scene is not executed.
        """
        self._run_followup(PLANT_FOLLOWUP, "statics", "power-plant-statics ok")

    def test_route22_rival_loss_blacks_out_by_starter(self):
        """A loss to the Route 22 rival blacks the player out and leaves the rival.

        Each starter has the pokered Route 22 party. Explore is the real
        dispatch. BattleState:finish is the blackout. The fight itself is not
        executed.
        """
        self._run_followup(LEAGUE_FOLLOWUP, "loss", "route22-loss ok")

if __name__ == '__main__':
    unittest.main()
