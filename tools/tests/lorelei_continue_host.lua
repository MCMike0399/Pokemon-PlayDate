-- Host proof for Continue of the lane-j Lorelei 1337 save.
local ROOT = assert(arg[1], "repo root required")
local SAVE = assert(arg[2], "save required")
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

json = {}
function json.decode(text) return decodeJson(text) end
function json.decodeFile(path)
    local full = path
    if path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    return decodeJson(readAll(full))
end

playdate = {
    file = { kFileRead = 3 },
    graphics = {},
    datastore = {},
}
function playdate.file.open(path)
    local full = path
    if path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    local ok, data = pcall(readAll, full)
    if not ok then return nil end
    local pos = 1
    return {
        read = function(_, count)
            local chunk = data:sub(pos, pos + count - 1)
            pos = pos + #chunk
            return chunk, #chunk
        end,
        close = function() end,
    }
end
function playdate.file.exists() return false end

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

local function step(label, fn)
    io.write("LOAD " .. label .. "\n")
    io.flush()
    local ok, err = xpcall(fn, function(e) return debug.traceback(tostring(e), 2) end)
    if not ok then
        io.write("FAIL " .. label .. "\n" .. err .. "\n")
        os.exit(1)
    end
end

step("domain", function()
    import "lib/oop"
    import "battle/dsl"
    import "battle/moves"
    import "data/fieldMoveBattleData"
    import "lib/rng"
    import "data/individualData"
    import "domain/individualStats"
    import "data/pokemon"
    import "domain/party"
    import "domain/storage"
    import "domain/inventory"
    import "data/items"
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
    import "game/saves"
end)

step("world", function()
    import "world/sourceMaps"
    import "world/tileRegistry"
    import "world/zone"
    import "world/importedMaps"
    import "game/shippedDataPolicy"
    import "game/sourceEventHandlers"
    import "game/sourceEvents"
    import "world/sourceActors"
    import "data/ceruleanContent"
    import "game/endgameStory"
end)

step("install", function()
    local provider = ImportedMaps({
        schema = 1,
        source_revision = "af519899719f0754965776faac0e836a3b906e6d",
        lazy = true,
    }, {
        create = function() error("decode must not build a zone") end,
        ensureKeys = function() end,
        release = function() end,
    })
    WorldDeltas.installDefinitionProvider(provider)
    SourceActors.register("pewter", SourceActors.describeSource)
    CeruleanContent.install()
    EndgameStory.install()
end)

local envelope = decodeJson(readAll(SAVE))
local payload = decodeJson(envelope.payload)
print("payload version", payload.version, "zones", payload.world.zone_count)

local policy = { sliceZones = {} }
for _, name in ipairs(SourceMaps.names()) do
    policy.sliceZones[SourceMaps._liveEntry(name).id] = true
end

local deps = {
    itemDefinitions = ItemData.definitions,
    validateWorld = WorldDeltas.validate,
    validateActors = SourceActors.validate,
    hiddenActors = SourceActors.hidden,
    resolveLocation = function(location, world)
        return WorldDeltas.resolveLocation(location, world, policy)
    end,
    resolvePlayerLocation = function(location, world)
        return WorldDeltas.resolveLocation(location, world, policy)
    end,
}

local function fail(message)
    io.write("FAIL " .. message .. "\n")
    os.exit(1)
end

local function clone(value)
    if type(value) ~= "table" then return value end
    local out = {}
    for key, item in pairs(value) do out[key] = clone(item) end
    return out
end

local function diff(path, left, right, seen)
    if type(left) ~= type(right) then
        fail(path .. " type " .. type(left) .. " vs " .. type(right))
    end
    if type(left) ~= "table" then
        if left ~= right then fail(path .. " " .. tostring(left) .. " vs " .. tostring(right)) end
        return
    end
    seen = seen or {}
    if seen[left] then return end
    seen[left] = true
    for key, value in pairs(left) do
        diff(path .. "." .. tostring(key), value, right[key], seen)
    end
    for key in pairs(right) do
        if left[key] == nil then fail(path .. " extra " .. tostring(key)) end
    end
end

local game = {
    getSessionDependencies = function()
        return {
            itemDefinitions = ItemData.definitions,
            validateWorld = WorldDeltas.validate,
            validateActors = SourceActors.validate,
            hiddenActors = SourceActors.hidden,
            resolveLocation = deps.resolveLocation,
            resolvePlayerLocation = deps.resolvePlayerLocation,
        }
    end,
}
GameSaves._installLegacyActors(game)
local wrapped = game:getSessionDependencies()
if wrapped.legacyActors ~= SourceActors.legacyStay then fail("continue did not publish the legacy actor proof") end

local gate = {root = "overworld", overworld = "explore", settled = true}

local function monView(mon)
    local moves = {}
    for index, id in ipairs(mon.moves) do
        moves[index] = {move = id, pp = mon.pp[id], maxPP = moveData[id].maxPP}
    end
    return {
        species = mon.species,
        name = mon.name,
        level = mon.level,
        hp = mon.hp,
        maxHP = mon.maxHP,
        status = mon.status,
        xp = mon.xp,
        moves = moves,
        pending = mon:getPendingMoveChoices(),
        traits = mon:attributes(),
        acquisition = clone(mon.acquisition),
    }
end

local function fossilByte(quests)
    local names = {OLD_AMBER = 31, DOME_FOSSIL = 41, HELIX_FOSSIL = 42}
    local byte = 0
    for id, value in pairs(quests) do
        if value == true and type(id) == "string" and id:sub(1, 12) == "wFossilItem:" then
            local item = names[id:sub(13)]
            if not item or byte ~= 0 then fail("fossil flags") end
            byte = item
        end
    end
    return byte
end

-- Observable Continue state. Every field is read from the live GameSession,
-- its Party, Storage, and Pokemon, not from the wire table just decoded.
local function sessionView(session)
    local party = session:party()
    local members = {}
    for index = 1, party:count() do members[index] = monView(party:get(index)) end
    local storage = session:storage()
    local boxes = {}
    local pc = 0
    for box = 1, 12 do
        local row = {}
        for index = 1, storage:count(box) do
            row[index] = monView(storage:get(index, box))
            pc = pc + 1
        end
        boxes[box] = row
    end
    local flags = session:flags()
    local hall = session:hallOfFame()
    local records = {}
    for teamIndex, team in ipairs(hall.teams) do
        records[teamIndex] = {}
        for memberIndex, member in ipairs(team) do
            records[teamIndex][memberIndex] = {species = member.species, level = member.level, name = member.name}
        end
    end
    local daycare = Daycare.observe(session)
    local quests, trainers = 0, 0
    for _, value in pairs(flags.quest) do if value == true then quests = quests + 1 end end
    for _, value in pairs(flags.trainers) do if value == true then trainers = trainers + 1 end end
    return {
        party = {active = party:activeIndex(), members = members},
        storage = {active = storage:activeBox(), boxes = boxes, count = pc},
        inventory = session:inventory():toData(),
        money = session:inventory():money(),
        itemStorage = session:itemStorage():toData(),
        flags = flags,
        flagCounts = {quest = quests, trainers = trainers},
        world = session:worldData(),
        location = session:location(),
        checkpoint = session:checkpoint(),
        actors = session:actorData(),
        rng = session:rngData(),
        worldRng = session:worldRngData(),
        daycare = {earned = daycare.earned, pokemon = daycare.pokemon},
        safari = session:safariData(),
        fossil = fossilByte(flags),
        hall = {version = hall.version, teams = records},
        names = session:title(),
    }
end

local continued, reason = SessionCodec.decode(payload, wrapped)
if not continued then fail("decode " .. tostring(reason)) end
local encoded, encodeReason = SessionCodec.encode(continued, gate)
if not encoded then fail("encode " .. tostring(encodeReason)) end
local resumed, resumeReason = SessionCodec.decode(encoded, wrapped)
if not resumed then fail("continue " .. tostring(resumeReason)) end
local before = sessionView(continued)
local after = sessionView(resumed)
diff("continue", before, after)
for _, key in ipairs({
    "title", "intro", "location", "checkpoint", "questFlags", "trainerFlags", "pokedex",
    "world", "party", "storage", "inventory", "itemStorage", "rng", "fieldWorld",
    "fieldTravel", "safari", "coins", "hallOfFame", "playTime", "daycare", "wFossilItem",
}) do
    diff(key, payload[key], encoded[key])
end
diff("worldMotion.actors", payload.worldMotion.actors, encoded.worldMotion.actors)
diff("worldMotion.rng", payload.worldMotion.rng, encoded.worldMotion.rng)

local expectedParty = {
    {species = "pidgeot", name = "PIDGEOT", level = 55, sex = "male", natureId = 17, abilitySlot = "first",
        moves = {"gust", "sandAttack", "quickAttack", "wingAttack"}, pp = {gust = 35, sandAttack = 15, quickAttack = 30, wingAttack = 35}},
    {species = "bellsprout", name = "BELLSPROUT", level = 15, sex = "female", natureId = 5, abilitySlot = "second",
        moves = {"vineWhip", "growth", "wrap", "cut"}, pp = {vineWhip = 15, growth = 40, wrap = 20, cut = 30}},
    {species = "dugtrio", name = "DUGTRIO", level = 45, sex = "female", natureId = 19, abilitySlot = "first",
        moves = {"scratch", "slash", "dig", "sandAttack"}, pp = {scratch = 35, slash = 20, dig = 10, sandAttack = 15}},
    {species = "lapras", name = "LAPRAS", level = 25, sex = "male", natureId = 13, abilitySlot = "first",
        moves = {"iceBeam", "bodySlam", "sing", "mist"}, pp = {iceBeam = 10, bodySlam = 15, sing = 15, mist = 30}},
    {species = "venonat", name = "VENONAT", level = 22, sex = "female", natureId = 15, abilitySlot = "first",
        moves = {"tackle", "disable"}, pp = {tackle = 35, disable = 20}},
    {species = "blastoise", name = "BLASTOISE", level = 60, sex = "male", natureId = 23, abilitySlot = "first",
        moves = {"strength", "iceBeam", "surf", "hydroPump"}, pp = {strength = 15, iceBeam = 10, surf = 15, hydroPump = 5}},
}
if #before.party.members ~= #expectedParty or before.storage.count ~= 0 or before.storage.active ~= 1 then
    fail("party or pc shape")
end
local learning = 0
for index, expect in ipairs(expectedParty) do
    local mon = before.party.members[index]
    if mon.species ~= expect.species or mon.name ~= expect.name or mon.level ~= expect.level then fail("party member " .. index) end
    if mon.traits.sex ~= expect.sex or mon.traits.natureId ~= expect.natureId or mon.traits.abilitySlot ~= expect.abilitySlot then
        fail("traits " .. expect.species)
    end
    if mon.traits.heldItem ~= "none" or mon.acquisition.kind ~= "neutral" or type(mon.traits.sexProvenance) ~= "table" then
        fail("acquisition " .. expect.species)
    end
    if #mon.moves ~= #expect.moves or #mon.pending ~= 0 then fail("moves " .. expect.species) end
    learning = learning + #mon.pending
    for moveIndex, id in ipairs(expect.moves) do
        if mon.moves[moveIndex].move ~= id or mon.moves[moveIndex].pp ~= expect.pp[id] then
            fail("pp " .. expect.species .. " " .. id)
        end
    end
end
local function quantity(slots, id)
    for _, slot in ipairs(slots) do
        if slot.id == id then return slot.quantity end
    end
    return 0
end
if before.money ~= 276 or quantity(before.inventory.slots, "domeFossil") ~= 1
    or quantity(before.itemStorage.slots, "potion") ~= 1 then
    fail("bag money or fossil item")
end
if before.flagCounts.quest ~= 149 or before.flagCounts.trainers ~= 168
    or before.flags.quest.EVENT_GOT_DOME_FOSSIL ~= true
    or before.flags.quest.EVENT_AUTOWALKED_INTO_LORELEIS_ROOM ~= true
    or before.flags.trainers["pokered:LORELEIS_ROOM:objects:1"] ~= false
    or before.fossil ~= 0 then
    fail("flags or fossil byte")
end
if before.world.zone_count ~= 8
    or before.location.zone_id ~= "pokered:LORELEIS_ROOM" or before.location.x ~= 5 or before.location.y ~= 5
    or before.location.facing ~= "up"
    or before.checkpoint.zone_id ~= "pokered:INDIGO_PLATEAU" then
    fail("world")
end
local actor = before.actors.actors[1]
if before.actors.count ~= 1 or actor.id ~= "pokered:LORELEIS_ROOM:objects:1"
    or actor.x ~= 6 or actor.y ~= 2 or actor.phase ~= "static" then
    fail("npc motion")
end
if before.rng.seed ~= "1" or before.rng.state ~= "1140868074" or before.rng.rolls ~= "64977"
    or before.worldRng.seed ~= "1" or before.worldRng.state ~= "1412288552" or before.worldRng.rolls ~= "7482" then
    fail("rng")
end
if before.daycare.earned ~= 0 or before.daycare.pokemon ~= nil
    or before.safari.active ~= false or before.safari.ending ~= "none" or before.safari.balls ~= 0
    or before.hall.version ~= 1 or #before.hall.teams ~= 0
    or before.names.playerName ~= "BLUE" or before.names.rivalName ~= "RED" then
    fail("daycare safari hall or names")
end

local plan = SourceEvents.plan("pokered:LORELEIS_ROOM:objects:1", {
    flags = before.flags.quest, trainers = before.flags.trainers, items = {}, can_add = {}, intro = continued:getIntro().stage,
})
if plan.status ~= "trainer-battle" or plan.steps[1].op ~= "trainer" then fail("lorelei fight " .. tostring(plan.status)) end

local illegal = clone(payload)
local offRoute = illegal.worldMotion.actors.actors[1]
offRoute.x, offRoute.y = 7, 3
offRoute.origin_x, offRoute.origin_y, offRoute.target_x, offRoute.target_y = 7, 3, 7, 3
if SessionCodec.decode(illegal, wrapped) ~= nil then fail("off-route scripted actor was accepted") end

local legacyPayload = clone(payload)
local delayed = legacyPayload.worldMotion.actors.actors[1]
delayed.phase = "delay"
delayed.x, delayed.y = 7, 3
delayed.origin_x, delayed.origin_y, delayed.target_x, delayed.target_y = 7, 3, 7, 3
delayed.delay_raw, delayed.delay_left = 37, 6
local migrated, migrateReason = SessionCodec.decode(legacyPayload, wrapped)
if not migrated then fail("legacy stay " .. tostring(migrateReason)) end
local kept = migrated:actorData().actors[1]
if kept.x ~= 6 or kept.y ~= 2 or kept.phase ~= "static" or kept.delay_left ~= 0 then
    fail("legacy stay was not published on the object tile")
end

print(string.format(
    "LORELEI_CONTINUE_OK party=%d money=%d actor=%d,%d fight=%s",
    continued:party():count(), continued:inventory():money(), actor.x, actor.y, plan.status))
print(string.format(
    "SEMANTIC_CONTINUE_OK party=%d pc=%d moves=%d traits=%d bag=%d money=%d flags=%d/%d world=%d actors=%d rng=%s/%s learning=%d daycare=%d safari=%s fossil=%d hall=%d names=%s/%s",
    #before.party.members, before.storage.count, #expectedParty, #expectedParty, #before.inventory.slots,
    before.money, before.flagCounts.quest, before.flagCounts.trainers, before.world.zone_count, before.actors.count,
    before.rng.rolls, before.worldRng.rolls, learning, before.daycare.earned,
    before.safari.active and "active" or "inactive", before.fossil, #before.hall.teams,
    before.names.playerName, before.names.rivalName))
