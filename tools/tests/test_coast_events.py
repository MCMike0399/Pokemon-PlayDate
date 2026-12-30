#!/usr/bin/env python3
"""Coast text in a production bundle, and the unregistered zCoast events."""
from tools.tests import _env as host_env

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST_PATH = Path("/var/tmp/m2-c1-coast-events-host.lua")

HOST = r'''
local ROOT = assert(arg[1], "root required")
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

playdate = { graphics = {}, file = { kFileRead = 3 } }
function playdate.file.open(path)
    local full = path
    if path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    local handle = io.open(full, "rb")
    if not handle then return nil end
    return {
        read = function(_, count) return handle:read(count) end,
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

step("IMPORT", function()
    import "lib/oop"
    import "game/sourceEvents"
    import "world/sourceActors"
    import "world/sourceMaps"
    import "game/hideoutTowerController"
    import "data/ceruleanContent"
    import "game/shippedDataPolicy"
    import "battle/dsl"
    import "battle/moves"
    import "lib/rng"
    import "data/individualData"
    import "domain/individualStats"
    import "data/pokemon"
    import "domain/party"
    import "domain/storage"
    import "domain/inventory"
    import "data/items"
    import "domain/items"
    import "domain/worldMotion"
    import "domain/itemStorage"
    import "domain/coinWallet"
    import "domain/safariGame"
    import "domain/fieldTravel"
    import "domain/decimalInteger"
    import "domain/gameSession"
    import "domain/npcTrades"
    import "domain/pokemonCodec"
    import "game/daycare"
    import "domain/sessionCodec"
    import "game/sourceText"
    import "game/eventText"
    import "game/trainerEvents"
    import "game/coastStoryWorld"
end)

local function opening(record)
    assert(type(record) == "table" and type(record.recipe) == "table", "dialogue record required")
    for _, row in ipairs(record.recipe) do
        if type(row.text) == "string" and row.text ~= "" then
            return row.text
        end
    end
    error("dialogue has no text")
end

local function identity(id)
    if not SourceEvents.has(id) then return "missing" end
    local descriptor = SourceEvents.descriptor(id)
    return tostring(descriptor.content) .. ":" .. tostring(descriptor.kind)
end

if COMMAND == "bundle-text" then
    local sidecar = io.open(SOURCE .. "data/zCoast/dialogue.json", "rb")
    if sidecar then
        sidecar:close()
        error("staged bundle still contains data/zCoast/dialogue.json")
    end
    local dev = io.open(SOURCE .. "dev/harness.lua", "rb")
    if dev then
        dev:close()
        error("staged bundle still contains dev/")
    end
    print("BUNDLE root=" .. ROOT)
    step("INSTALL", CoastStoryWorld.install)
    local labels = {
        {"blaine", "_CinnabarGymBlainePreBattleText"},
        {"nurse", "_PokemonCenterWelcomeText"},
        {"articuno", "_SeafoamIslandsB4FArticunoBattleText"},
    }
    for _, row in ipairs(labels) do
        local name, label = row[1], row[2]
        local ok, record = pcall(CoastStory.articunoText, label)
        if not ok then
            print("TEXT " .. name .. " ERROR " .. flatten(record))
        else
            print("TEXT " .. name .. "=" .. opening(record))
        end
    end
    os.exit(0)
end

if COMMAND == "render" then
    -- Play draws event and sign copy through EventState:pages, which is
    -- SourceEvents.pages, and trainer prize lines the same way.
    if not step("INSTALL", CoastStoryWorld.install) then os.exit(1) end
    local function sortedKeys(map)
        local list = {}
        for id in pairs(map) do list[#list + 1] = id end
        table.sort(list)
        return list
    end
    local function addLabel(bucket, label)
        if type(label) == "string" and (label:sub(1, 1) == "_" or label:sub(-4) == "Text") then
            bucket[#bucket + 1] = label
        end
    end
    local function addList(bucket, list)
        if type(list) ~= "table" then
            addLabel(bucket, list)
            return
        end
        for _, label in ipairs(list) do addLabel(bucket, label) end
    end
    local function collect(descriptor, bucket)
        if type(descriptor) ~= "table" then return end
        addList(bucket, descriptor.before)
        addList(bucket, descriptor.after)
        addList(bucket, descriptor.won)
        addList(bucket, descriptor.lost)
        addList(bucket, descriptor.success)
        addList(bucket, descriptor.full)
        addList(bucket, descriptor.completed)
        if type(descriptor.reward) == "table" then collect(descriptor.reward, bucket) end
        if type(descriptor.steps) == "table" then
            for _, row in ipairs(descriptor.steps) do
                addList(bucket, row.labels)
                addLabel(bucket, row.welcome)
                addLabel(bucket, row.prompt)
                addLabel(bucket, row.before)
                addLabel(bucket, row.after)
                addLabel(bucket, row.farewell)
            end
        end
        if type(descriptor.cases) == "table" then
            for _, caseRow in ipairs(descriptor.cases) do
                if type(caseRow["then"]) == "table" then collect(caseRow["then"], bucket) end
            end
        end
        if type(descriptor.otherwise) == "table" then collect(descriptor.otherwise, bucket) end
    end
    local function playRam(id, descriptor)
        local ram = { player = "RED" }
        local trainer = SourceEvents.trainerDefinition(id)
        if trainer and type(trainer.payout) == "number" then
            ram.wAmountMoneyWon = trainer.payout
        end
        local item = descriptor.item
        if type(descriptor.reward) == "table" and type(descriptor.reward.item) == "string" then
            item = descriptor.reward.item
        end
        if type(item) == "string" and ItemData.definitions[item] then
            local name = ItemData.definitions[item].name
            ram.wStringBuffer = name
            ram.wNameBuffer = name
        end
        return ram
    end
    local eventIds = sortedKeys(SourceEvents._contentField("data/zCoast/", "events", "events"))
    local signIds = sortedKeys(SourceEvents._contentField("data/zCoast/", "events", "signs"))
    local seenEvent = {}
    for _, id in ipairs(eventIds) do seenEvent[id] = true end
    for id in pairs(CoastStory.gymEvents()) do
        if not seenEvent[id] then
            eventIds[#eventIds + 1] = id
            seenEvent[id] = true
        end
    end
    table.sort(eventIds)
    local signLabels, eventLabels, failed = {}, {}, {}
    local diaryPage
    local function renderGroup(ids, bucket)
        for _, id in ipairs(ids) do
            local descriptor = SourceEvents.descriptor(id)
            local labels = {}
            collect(descriptor, labels)
            if descriptor.kind == "trainer" and descriptor.won then
                labels[#labels + 1] = "_MoneyForWinningText"
            end
            local ram = playRam(id, descriptor)
            for _, label in ipairs(labels) do
                bucket[label] = true
                local pages
                local ok, err = xpcall(function()
                    pages = SourceEvents.pages(id, { label }, ram)
                    assert(type(pages) == "table" and #pages > 0, "no pages")
                    for _, page in ipairs(pages) do
                        assert(type(page.text) == "string" and page.text ~= "", "empty page")
                    end
                end, function(e) return debug.traceback(tostring(e), 2) end)
                if not ok then
                    failed[label] = flatten(err)
                elseif label == "_PokemonMansionB1FDiaryText" then
                    diaryPage = pages[1].text
                end
            end
        end
    end
    renderGroup(signIds, signLabels)
    renderGroup(eventIds, eventLabels)
    local function count(map)
        local n = 0
        for _ in pairs(map) do n = n + 1 end
        return n
    end
    local names = {}
    for label in pairs(failed) do names[#names + 1] = label end
    table.sort(names)
    print(string.format(
        "RENDER signs=%d events=%d sign-texts=%d event-texts=%d failed=%d",
        #signIds, #eventIds, count(signLabels), count(eventLabels), #names))
    if diaryPage then
        print("DIARY " .. diaryPage:gsub("\n", " | "))
    end
    for _, label in ipairs(names) do
        print("FAIL " .. label .. " " .. failed[label])
    end
    os.exit(#names > 0 and 1 or 0)
end

if COMMAND ~= "play" then
    error("unknown command")
end

step("INSTALL", CoastStoryWorld.install)

local ROUTE = "pokered:ROUTE_19:objects:1"
local PICKUP = "pokered:POKEMON_MANSION_1F:objects:2"
local GIRL = "pokered:CINNABAR_ISLAND:objects:1"
local MART = "pokered:CINNABAR_MART:objects:1"
local OMITTED = {
    "pokered:CINNABAR_POKECENTER:objects:1",
    "pokered:POKEMON_MANSION_3F:objects:3",
    "pokered:POKEMON_MANSION_B1F:objects:4",
}

local function accept(value) return value end

local function newSession()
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
    return session
end

local function continueSession(session)
    local gate = {root = "overworld", overworld = "explore", settled = true}
    local record, reason = SessionCodec.encode(session, gate)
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

local function observe(session, mode)
    local bag = session:inventory()
    local items, canAdd = {}, {}
    for _, itemID in ipairs(SourceEvents.itemIDs()) do
        items[itemID] = bag:quantity(itemID)
        canAdd[itemID] = bag:canAdd(itemID, 1) == true
    end
    return {
        intro = session:getIntro().stage,
        flags = session:flags().quest,
        trainers = session:flags().trainers,
        items = items,
        can_add = canAdd,
        mode = mode or "talk",
    }
end

local function makeGame(session, id)
    if WorldDeltas == nil then
        WorldDeltas = { export = function() return {} end }
    end
    local npc = {
        gridX = 8, gridY = 7, facing = "left", x = 128, y = 112,
        def = { source_event_id = id },
        faceTowards = function() end,
    }
    local pushed = {}
    local game = {
        session = session,
        player = { gridX = 7, gridY = 7, facing = "right", isMoving = false },
        camera = { x = 0, y = 0 },
        pushed = pushed,
        npcManager = {
            npcs = { npc },
            getNPCAt = function(_, x, y)
                if npc.gridX == x and npc.gridY == y then return npc end
            end,
            motion = { requestInteraction = function() return false end },
        },
        machine = {
            getCurrent = function() return "overworld" end,
            depth = function() return 1 end,
            get = function(_, name) return name == "event" and {} or nil end,
            push = function(_, name, eventId, options)
                pushed[#pushed + 1] = { name = name, id = eventId, options = options }
            end,
        },
    }
    game.trainers = TrainerEvents(game)
    currentZone = { stableID = "pokered:ROUTE_19", width = 40, height = 40 }
    return game
end

step("ROSTER", function()
    local catalog = json.decodeFile("data/contentCache/catalog.json")
    local name = catalog.packages["data/zCoast/"]
    if not name then
        print("ROSTER missing-package")
        return
    end
    local index = json.decodeFile("data/contentCache/" .. name .. ".json")
    local counts = {}
    local registered = 0
    for id in pairs(index.ordinary_trainers) do
        if SourceEvents.has(id) then
            registered = registered + 1
            local map = id:match("^pokered:([^:]+):")
            counts[map] = (counts[map] or 0) + 1
        end
    end
    local mansion = 0
    for map, count in pairs(counts) do
        if map:find("POKEMON_MANSION", 1, true) then mansion = mansion + count end
    end
    local omitted = identity(OMITTED[1]) == "coastGym:program"
        and identity(OMITTED[2]) == "coastGym:pickup"
        and identity(OMITTED[3]) == "coastGym:pickup"
    print(string.format(
        "ROSTER route19=%d route20=%d route21=%d mansion=%d registered=%d omitted=%s",
        counts.ROUTE_19 or 0, counts.ROUTE_20 or 0, counts.ROUTE_21 or 0,
        mansion, registered, omitted and "yes" or "no"))
end)

print(string.format(
    "DUP nurse=%s potion=%s restore=%s key=%s route=%s",
    identity(OMITTED[1]), identity(OMITTED[2]), identity(OMITTED[3]),
    identity("pokered:POKEMON_MANSION_B1F:objects:8"), identity(ROUTE)))

step("SIGHT", function()
    local session = newSession()
    local game = makeGame(session, ROUTE)
    if not SourceActors.trySight(game) then
        print("SIGHT missed")
        return
    end
    local pushed = game.pushed[#game.pushed]
    local mode = pushed.options and pushed.options.mode or "talk"
    local plan = SourceEvents.plan(pushed.id, observe(session, mode))
    local battle = plan.steps[1]
    print(string.format(
        "SIGHT dispatched=%s status=%s op=%s mode=%s",
        tostring(pushed.id), tostring(plan.status), tostring(battle and battle.op), tostring(battle and battle.mode)))
end)

step("TALK", function()
    local session = newSession()
    local game = makeGame(session, ROUTE)
    local npc = game.npcManager.npcs[1]
    SourceActors.interact(game, npc, ROUTE)
    local plan = SourceEvents.plan(ROUTE, observe(session, "talk"))
    local battle = plan.steps[1]
    print(string.format(
        "TALK status=%s op=%s mode=%s id=%s",
        tostring(plan.status), tostring(battle and battle.op), tostring(battle and battle.mode), tostring(battle and battle.id)))
end)

step("DEFEAT", function()
    if not SourceEvents.has(ROUTE) then
        print("DEFEAT missing-event")
        return
    end
    local session = newSession()
    local money = session:inventory():money()
    local roster = SourceEvents.trainerDefinition(ROUTE)
    local payout = roster and roster.payout or 0
    local expected = { flags = {}, items = {}, trainers = { [ROUTE] = false }, money = money }
    local changes = {
        flags = {}, items = {}, trainers = { [ROUTE] = true },
        money = { op = "credit", amount = payout },
    }
    SourceEvents.victoryChanges(ROUTE, session, expected, changes)
    local accepted, problem = session:transact(expected, changes)
    if not accepted then error(problem or "defeat transact failed") end
    local loaded, why = continueSession(session)
    if not loaded then error(why or "defeat reload failed") end
    local game = makeGame(loaded, ROUTE)
    local sight = SourceActors.trySight(game)
    local plan = SourceEvents.plan(ROUTE, observe(loaded, "talk"))
    print(string.format(
        "DEFEAT stayed=%s sight-after=%s plan=%s",
        tostring(loaded:trainerDefeated(ROUTE)), tostring(sight), tostring(plan.status)))
end)

step("PICKUP", function()
    if not SourceEvents.has(PICKUP) then
        print("PICKUP missing-event")
        return
    end
    local session = newSession()
    local plan = SourceEvents.plan(PICKUP, observe(session, "talk"))
    local accepted, problem = session:transact(plan.expected, plan.changes)
    if not accepted then error(problem or "pickup transact failed") end
    local again = SourceEvents.plan(PICKUP, observe(session, "talk"))
    local loaded, why = continueSession(session)
    if not loaded then error(why or "pickup reload failed") end
    local flag = SourceEvents.pickupFlag(PICKUP)
    local replan = SourceEvents.plan(PICKUP, observe(loaded, "talk"))
    print(string.format(
        "PICKUP first=%s qty=%d second=%s reload-flag=%s reload-qty=%d reload=%s",
        plan.status, session:inventory():quantity("escapeRope"), again.status,
        tostring(loaded:questFlag(flag)), loaded:inventory():quantity("escapeRope"), replan.status))
end)

step("GIRL", function()
    if not SourceEvents.has(GIRL) then
        print("GIRL missing-event")
        return
    end
    local session = newSession()
    local plan = SourceEvents.plan(GIRL, observe(session, "talk"))
    local pages = SourceEvents.pages(GIRL, plan.steps[1].labels, plan.ram)
    local text = pages[1].text:gsub("\n", " ")
    print("GIRL " .. text)
end)

step("MART", function()
    if not SourceEvents.has(MART) then
        print("MART missing-event")
        return
    end
    local session = newSession()
    local plan = SourceEvents.plan(MART, observe(session, "talk"))
    local shop = plan.steps[1]
    local expected = { "ultraBall", "greatBall", "hyperPotion", "maxRepel", "escapeRope", "fullHeal", "revive" }
    local stock = ItemData.marts[shop.id]
    local match = type(stock) == "table" and #stock == #expected
    if match then
        for index, item in ipairs(expected) do
            if stock[index] ~= item then match = false end
        end
    end
    assert(session:inventory():credit(3000))
    local bought = expected[1]
    local before = session:inventory():money()
    local beforeQty = session:inventory():quantity(bought)
    local boughtOk = Items.buy(session:inventory(), shop.id, bought, 1)
    print(string.format(
        "MART shop=%s stock=%s buy=%s money=%d->%d qty=%d->%d",
        tostring(shop.id), match and "match" or "differ", tostring(boughtOk),
        before, session:inventory():money(), beforeQty, session:inventory():quantity(bought)))
end)
'''


_PLAY = {}


def _lua(root, command):
    HOST_PATH.write_text(HOST)
    completed = subprocess.run(
        [host_env.lua_binary(), str(HOST_PATH), str(root), command],
        check=False,
        capture_output=True,
        text=True,
    )
    return completed.returncode, completed.stdout + completed.stderr


class CoastEventTests(unittest.TestCase):
    def test_production_bundle_resolves_blaine_nurse_and_articuno(self):
        stage = Path(tempfile.mkdtemp(prefix="m2-c1-stage-", dir="/var/tmp"))
        self.addCleanup(shutil.rmtree, stage, True)
        from tools.build import stage_production
        stage_production(ROOT, stage)
        source = stage / "Source"
        self.assertFalse((source / "data/zCoast/dialogue.json").exists())
        self.assertFalse((source / "data/zCoast/events.json").exists())
        self.assertFalse((source / "data/zCoast/trainers.json").exists())
        self.assertFalse((source / "data/zCoast/sprites.json").exists())
        self.assertFalse((source / "dev").exists())
        code, output = _lua(stage, "bundle-text")
        self.assertIn(f"BUNDLE root={stage}", output)
        self.assertIn("TEXT blaine=Hah!", output, output)
        self.assertIn("TEXT nurse=Welcome to our", output, output)
        self.assertIn("TEXT articuno=Gyaoo!@", output, output)
        self.assertEqual(code, 0, output)
        self.assertNotIn("TEXT blaine ERROR", output)
        self.assertNotIn("TEXT nurse ERROR", output)
        self.assertNotIn("TEXT articuno ERROR", output)

    def test_every_coast_sign_and_event_text_renders(self):
        code, output = _lua(ROOT, "render")
        failed = [line for line in output.splitlines() if line.startswith("FAIL ")]
        self.assertEqual(code, 0, output)
        self.assertEqual(failed, [], "\n".join(failed))
        render = next(line for line in output.splitlines() if line.startswith("RENDER "))
        self.assertRegex(render, r"signs=\d+ events=\d+ sign-texts=\d+ event-texts=\d+ failed=0")
        self.assertIn("DIARY Diary; Sept. 1", output)

    def _play(self):
        if "output" not in _PLAY:
            code, output = _lua(ROOT, "play")
            _PLAY["code"] = code
            _PLAY["output"] = output
        return _PLAY["code"], _PLAY["output"]

    def test_route_19_trainer_spots_the_player_and_starts_a_battle(self):
        code, output = self._play()
        self.assertEqual(code, 0, output)
        self.assertIn("ROSTER route19=10 route20=10 route21=9 mansion=6 registered=35 omitted=yes", output, output)
        self.assertIn("SIGHT dispatched=pokered:ROUTE_19:objects:1 status=trainer-battle op=trainer mode=sight", output, output)
        self.assertIn("DUP nurse=coastGym:program potion=coastGym:pickup restore=coastGym:pickup key=zCoast:pickup route=zCoast:trainer", output, output)

    def test_talking_to_a_trainer_works(self):
        _, output = self._play()
        self.assertIn("TALK status=trainer-battle op=trainer mode=talk id=pokered:ROUTE_19:objects:1", output, output)

    def test_a_defeat_stays_after_save_and_reload(self):
        _, output = self._play()
        self.assertIn("DEFEAT stayed=true sight-after=false plan=ready", output, output)

    def test_a_mansion_pickup_is_granted_once_and_stays_gone(self):
        _, output = self._play()
        self.assertIn("PICKUP first=ready qty=1 second=already-complete reload-flag=true reload-qty=1 reload=already-complete", output, output)

    def test_the_island_girl_speaks(self):
        _, output = self._play()
        self.assertIn("GIRL ", output, output)
        girl = next(line for line in output.splitlines() if line.startswith("GIRL "))
        self.assertNotIn("missing-event", girl)
        self.assertNotIn("ERROR", girl)
        self.assertIn("CINNABAR GYM's", girl)

    def test_the_mart_clerk_opens_its_stock_and_a_purchase_changes_money_and_bag(self):
        _, output = self._play()
        matched = [line for line in output.splitlines() if line.startswith("MART ")]
        self.assertEqual(len(matched), 1, output)
        line = matched[0]
        self.assertIn("shop=cinnabarMartClerkText", line)
        self.assertIn("stock=match", line)
        self.assertIn("buy=true", line)
        self.assertIn("qty=0->1", line)
        money = line.split("money=", 1)[1].split(" ", 1)[0]
        before, after = (int(part) for part in money.split("->"))
        self.assertGreater(before, after)
        self.assertNotIn("missing-event", line)
        self.assertNotIn("ERROR", line)
