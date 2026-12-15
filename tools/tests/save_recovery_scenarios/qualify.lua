-- Drive the production SaveStore on a private directory.
-- Each invocation is one process. stdout is one JSON object.
local script = debug.getinfo(1, "S").source:sub(2)
local scenario_dir = script:match("^(.*)/")
local repo = scenario_dir .. "/../../.."
local root = assert(arg[1], "data directory required")
local command = assert(arg[2], "command required")

local NULL = {}

local function load_playdate(path)
    local handle = assert(io.open(path, "r"))
    local source = assert(handle:read("a"))
    handle:close()
    source = source:gsub("([%w_%.]+)%s*([%+%-])=%s*", "%1 = %1 %2 ")
    return assert(load(source, "@" .. path))
end

local loaded = {}
function import(name)
    if loaded[name] then return end
    loaded[name] = true
    local chunk = load_playdate(repo .. "/Source/" .. name .. ".lua")
    chunk()
end

local function quote(text)
    local out = {'"'}
    for i = 1, #text do
        local c = text:sub(i, i)
        local b = c:byte()
        if c == '"' then out[#out + 1] = '\\"'
        elseif c == "\\" then out[#out + 1] = "\\\\"
        elseif c == "\n" then out[#out + 1] = "\\n"
        elseif c == "\r" then out[#out + 1] = "\\r"
        elseif c == "\t" then out[#out + 1] = "\\t"
        elseif b < 32 then out[#out + 1] = string.format("\\u%04x", b)
        else out[#out + 1] = c
        end
    end
    out[#out + 1] = '"'
    return table.concat(out)
end

local function encode(value)
    if value == NULL then return "null" end
    local kind = type(value)
    if kind == "nil" then return "null" end
    if kind == "boolean" then return value and "true" or "false" end
    if kind == "number" then
        assert(math.type(value) == "integer", "json number must be an integer")
        return string.format("%d", value)
    end
    if kind == "string" then return quote(value) end
    assert(kind == "table" and getmetatable(value) == nil, "json value must be a plain table")
    local count, max_key, object = 0, 0, false
    for key in pairs(value) do
        count = count + 1
        if math.type(key) ~= "integer" or key < 1 then
            object = true
            break
        end
        if key > max_key then max_key = key end
    end
    if not object and (count == 0 or max_key == count) then
        local parts = {}
        for index = 1, count do parts[index] = encode(value[index]) end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    local keys = {}
    for key in pairs(value) do
        assert(type(key) == "string", "json object key must be a string")
        keys[#keys + 1] = key
    end
    table.sort(keys)
    local parts = {}
    for _, key in ipairs(keys) do
        parts[#parts + 1] = quote(key) .. ":" .. encode(value[key])
    end
    return "{" .. table.concat(parts, ",") .. "}"
end

json = {}
function json.encode(value)
    return encode(value)
end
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
            if c == '"' then
                i = i + 1
                return table.concat(out)
            end
            if c == "\\" then
                local esc = text:sub(i + 1, i + 1)
                local simple = {
                    ['"'] = '"', ["\\"] = "\\", ["/"] = "/",
                    b = "\b", f = "\f", n = "\n", r = "\r", t = "\t",
                }
                if esc == "u" then
                    local hex = text:sub(i + 2, i + 5)
                    local code = tonumber(hex, 16)
                    if code == nil then error("bad unicode escape") end
                    out[#out + 1] = utf8.char(code)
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
        local value = assert(tonumber(text:sub(start, i - 1)), "bad number")
        return math.tointeger(value) or value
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
                assert(mark == ",", "expected comma in array")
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
                local key = parse_string()
                skip()
                assert(peek() == ":", "expected colon")
                i = i + 1
                object[key] = parse()
                skip()
                local mark = peek()
                if mark == "}" then i = i + 1; return object end
                assert(mark == ",", "expected comma in object")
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
    local handle = assert(io.open(repo .. "/Source/" .. path, "r"))
    local text = assert(handle:read("a"))
    handle:close()
    return json.decode(text)
end

import("lib/oop")
import("battle/dsl")
import("battle/moves")
import("data/fieldMoveBattleData")
import("lib/rng")
import("data/individualData")
import("domain/individualStats")
import("data/pokemon")
import("data/pokedexData")
import("domain/party")
import("domain/storage")
import("domain/inventory")
import("data/items")
import("domain/worldMotion")
import("domain/itemStorage")
import("domain/coinWallet")
import("domain/safariGame")
import("domain/fieldTravel")
import("domain/decimalInteger")
import("domain/gameSession")
import("domain/npcTrades")
import("domain/pokemonCodec")
import("game/daycare")
import("domain/sessionCodec")
import("domain/saveStore")
import("domain/hallOfFame")

local function pid()
    local handle = assert(io.open("/proc/self/stat", "r"))
    local stat = handle:read("l")
    handle:close()
    return assert(tonumber(stat:match("^(%d+)")))
end

local function join(path)
    if path == nil or path == "" or path == "." then return root end
    return root .. "/" .. path
end

local function read_any(path)
    local handle = io.open(path, "rb")
    if not handle then return nil end
    local data = handle:read("a") or ""
    handle:close()
    return data
end

local function read_file(path)
    local handle = io.open(join(path), "rb")
    if not handle then return nil, "missing" end
    local data = handle:read("a") or ""
    handle:close()
    return data
end

local function write_file(path, bytes)
    local handle = assert(io.open(join(path), "wb"))
    handle:write(bytes)
    handle:flush()
    handle:close()
    return true
end

local stall_candidate = false

local function filesystem()
    return {
        read = read_file,
        write = function(path, bytes)
            if stall_candidate and path:find(".candidate.json", 1, true) then
                stall_candidate = false
                local partial = bytes:sub(1, math.floor(#bytes / 2))
                if #partial < 1 then partial = bytes:sub(1, 1) end
                write_file(path, partial)
                local marker = assert(io.open(root .. "/MIDWRITE", "w"))
                marker:write(string.format("%d\n%d\n%d\n", #bytes, #partial, pid()))
                marker:close()
                local limit = os.time() + 45
                while os.time() < limit do
                    os.execute("sleep 0.2")
                end
                error("writer was not killed")
            end
            return write_file(path, bytes)
        end,
        rename = function(from, to)
            local ok, err = os.rename(join(from), join(to))
            if ok then return true end
            return false, tostring(err)
        end,
        remove = function(path)
            if os.remove(join(path)) then return true end
            return false, "remove-failed"
        end,
        list = function(path)
            local full = join(path)
            local handle = io.popen(string.format("find %q -mindepth 1 -maxdepth 1 -printf '%%f\\n'", full))
            if not handle then return nil, "list-failed" end
            local names = {}
            for line in handle:lines() do
                if line ~= "" then names[#names + 1] = line end
            end
            local ok = handle:close()
            if not ok then return nil, "list-failed" end
            table.sort(names)
            return names
        end,
    }
end

local BADGE_IDS = {
    "BADGE_BOULDER", "BADGE_CASCADE", "BADGE_THUNDER", "BADGE_RAINBOW",
    "BADGE_SOUL", "BADGE_MARSH", "BADGE_VOLCANO", "BADGE_EARTH",
}

local PALLET = {zone_id = "pokered:PALLET_TOWN", x = 5, y = 6}
local BEDROOM = {zone_id = "pokered:REDS_HOUSE_2F", x = 7, y = 1}
local ROUTE = {zone_id = "pokered:ROUTE_1", x = 10, y = 18}

local GATE = {root = "overworld", overworld = "explore", settled = true}

local function session_dependencies()
    local function accept(value) return value end
    return {
        validateWorld = accept,
        resolveLocation = accept,
        resolvePlayerLocation = accept,
        itemDefinitions = ItemData.definitions,
    }
end

local function session_store()
    return SessionCodec.store("adventure", session_dependencies(), filesystem())
end

local function set_clock(session, hours, minutes)
    GameSession._state(session).playTime = PlayTime.normalize({
        hours = hours, minutes = minutes, seconds = 0, frames = 0, maxed = false,
    })
end

local function deposit(session, species, level)
    local ok, reason = session:recruit(Pokemon(species, level))
    assert(ok, tostring(reason))
end

local function base_session(player, place)
    local session = GameSession.newSession(session_dependencies(), {
        world = {schema = 1, zones = {}, zone_count = 0},
        location = {zone_id = place.zone_id, x = place.x, y = place.y, facing = "down"},
        seed = 1,
    })
    assert(session:setPlayerName(player))
    assert(session:setRivalName("BLUE"))
    assert(session:setIntro({
        stage = "done", starter = "charmander", rivalStarter = "squirtle", rivalOutcome = true,
    }))
    return session
end

local function hall_members(first, level, name_at)
    local members = {}
    for offset = 0, 5 do
        members[#members + 1] = {
            species = PokedexData[first + offset].species,
            name = string.format("H%02d", name_at + offset),
            level = level,
        }
    end
    return members
end

local function build_full_session()
    local session = base_session("RED", PALLET)
    set_clock(session, 12, 34)
    assert(session:inventory():credit(123456))
    assert(session:inventory():add("potion", 5))
    for _, id in ipairs(BADGE_IDS) do
        assert(session:setQuestFlag(id, true))
    end
    assert(session:setQuestFlag("qualification:full-pc-hall", true))
    assert(session:setTrainerDefeated("pokered:BROCK", true))
    for index = 1, Party.CAPACITY do
        deposit(session, PokedexData[index].species, 65)
    end
    assert(session:recordHallOfFame(hall_members(1, 65, 1)))
    assert(session:recordHallOfFame(hall_members(7, 70, 7)))
    local dex_count = #PokedexData
    for box = 1, Storage.BOX_COUNT do
        assert(session:storage():selectBox(box))
        for slot = 1, Storage.BOX_CAPACITY do
            local index = (box - 1) * Storage.BOX_CAPACITY + slot
            local species = PokedexData[((index - 1) % dex_count) + 1].species
            deposit(session, species, ((index - 1) % 100) + 1)
        end
    end
    return session
end

local function build_scratch_session()
    local session = base_session("BLUE", ROUTE)
    set_clock(session, 0, 1)
    assert(session:setQuestFlag("qualification:scratch", true))
    deposit(session, "charmander", 3)
    return session
end

local function build_fresh_session()
    local session = GameSession.newSession(session_dependencies(), {
        world = {schema = 1, zones = {}, zone_count = 0},
        location = {zone_id = BEDROOM.zone_id, x = BEDROOM.x, y = BEDROOM.y, facing = "down"},
        seed = 1,
    })
    assert(session:setPlayerName("ASH"))
    assert(session:setRivalName("BLUE"))
    assert(session:setIntro({stage = "pre_oak"}))
    set_clock(session, 0, 0)
    assert(session:setQuestFlag("qualification:fresh", true))
    return session
end

local function build_older_session()
    local session = base_session("RED", BEDROOM)
    set_clock(session, 1, 5)
    assert(session:inventory():credit(1000))
    assert(session:setQuestFlag("BADGE_BOULDER", true))
    assert(session:setQuestFlag("qualification:older", true))
    deposit(session, "charmander", 7)
    deposit(session, "bulbasaur", 5)
    deposit(session, "squirtle", 5)
    assert(session:storage():deposit(session:party(), 3))
    assert(session:storage():deposit(session:party(), 2))
    return session
end

local function build_newer_session()
    local session = base_session("BLUE", ROUTE)
    set_clock(session, 2, 10)
    assert(session:inventory():credit(2000))
    assert(session:setQuestFlag("BADGE_BOULDER", true))
    assert(session:setQuestFlag("BADGE_CASCADE", true))
    assert(session:setQuestFlag("qualification:newer", true))
    for index = 1, 8 do
        local level = PokedexData[index].species == "squirtle" and 8 or 5
        deposit(session, PokedexData[index].species, level)
    end
    return session
end

local function build_interrupted_session()
    local session = base_session("LOST", ROUTE)
    set_clock(session, 3, 0)
    assert(session:inventory():credit(3000))
    assert(session:setQuestFlag("qualification:interrupted", true))
    deposit(session, "charmander", 4)
    return session
end

local session_builders = {
    older = build_older_session,
    newer = build_newer_session,
    fresh = build_fresh_session,
    interrupted = build_interrupted_session,
    scratch = build_scratch_session,
    full = build_full_session,
}

local function flag_list(map)
    local keys = {}
    for id, value in pairs(map) do
        if value then keys[#keys + 1] = id end
    end
    table.sort(keys)
    return keys
end

local function mon_fields(mon)
    local moves = {}
    for index, key in ipairs(mon.moves) do moves[index] = key end
    return {
        species = mon.species,
        name = mon.name,
        level = mon.level,
        xp = mon.xp,
        hp = mon.hp,
        maxHP = mon.maxHP,
        moves = moves,
        status = mon.status or "none",
    }
end

local function session_projection(session)
    local party = {}
    for _, mon in ipairs(session:party():members()) do
        party[#party + 1] = mon_fields(mon)
    end
    local stored = {}
    local box_counts = {}
    for box = 1, Storage.BOX_COUNT do
        box_counts[box] = session:storage():count(box)
        for index = 1, box_counts[box] do
            local shown = mon_fields(session:storage():get(index, box))
            shown.box = box
            shown.slot = index
            stored[#stored + 1] = shown
        end
    end
    local slots = {}
    for _, item in ipairs(session:inventory():slots()) do
        slots[#slots + 1] = {id = item.id, quantity = item.quantity}
    end
    local held = GameSession._state(session).daycare
    local title = session:title()
    local flags = session:flags()
    local dex = session:pokedex()
    return {
        playerName = title.playerName,
        rivalName = title.rivalName,
        money = session:inventory():money(),
        coins = session:coins(),
        questFlags = flag_list(flags.quest),
        trainerFlags = flag_list(flags.trainers),
        owned = flag_list(dex.owned),
        seen = flag_list(dex.seen),
        playTime = session:playTime(),
        intro = session:getIntro(),
        location = session:location(),
        checkpoint = session:checkpoint(),
        hallOfFame = session:hallOfFame(),
        safari = session:safariData(),
        fieldTravel = session:fieldTravelData(),
        fieldWorld = session:fieldWorldData(),
        world = session:worldData(),
        rng = session:rngData(),
        worldRng = session:worldRngData(),
        actors = session:actorData(),
        daycare = {earned = held.earned, holding = held.mon ~= nil},
        inventory = slots,
        party = party,
        stored = stored,
        boxCounts = box_counts,
    }
end

local function diff_at(path, left, right)
    if type(left) ~= type(right) then return path end
    if type(left) ~= "table" then
        if left ~= right then return path end
        return nil
    end
    if getmetatable(left) ~= nil or getmetatable(right) ~= nil then return path end
    local seen = {}
    for key, value in pairs(left) do
        seen[key] = true
        local found = diff_at(path .. "." .. tostring(key), value, right[key])
        if found then return found end
    end
    for key in pairs(right) do
        if not seen[key] then return path .. "." .. tostring(key) end
    end
    return nil
end

local function session_summary(projected)
    local party = {}
    for index, mon in ipairs(projected.party) do
        party[index] = {species = mon.species, name = mon.name, level = mon.level, moves = mon.moves}
    end
    local first = projected.stored[1]
    local last = projected.stored[#projected.stored]
    local stored = {}
    for index, mon in ipairs(projected.stored) do
        stored[index] = {species = mon.species, level = mon.level, name = mon.name}
    end
    return {
        playerName = projected.playerName,
        rivalName = projected.rivalName,
        money = projected.money,
        coins = projected.coins,
        questFlags = projected.questFlags,
        trainerFlags = projected.trainerFlags,
        ownedCount = #projected.owned,
        seenCount = #projected.seen,
        playTime = projected.playTime,
        intro = projected.intro,
        location = projected.location,
        checkpoint = projected.checkpoint,
        hallOfFame = projected.hallOfFame,
        inventory = projected.inventory,
        party = party,
        storageCount = #projected.stored,
        boxCounts = projected.boxCounts,
        firstStored = first and {
            box = first.box, slot = first.slot, species = first.species,
            name = first.name, level = first.level,
        } or NULL,
        lastStored = last and {
            box = last.box, slot = last.slot, species = last.species,
            name = last.name, level = last.level,
        } or NULL,
        daycare = projected.daycare,
        stored = stored,
    }
end

local function save_session(name)
    local build = assert(session_builders[name], "unknown session " .. tostring(name))
    local ok, meta = SessionCodec.save(session_store(), build(), GATE)
    local reason = NULL
    if meta then reason = meta.error or meta.reason or NULL end
    return {
        ok = ok == true,
        reason = reason,
        slot = meta and meta.slot or NULL,
        sequence = meta and meta.sequence or NULL,
        pid = pid(),
    }
end

local function badge_count(list)
    local have = {}
    for _, id in ipairs(list or {}) do have[id] = true end
    local count = 0
    for _, id in ipairs(BADGE_IDS) do
        if have[id] then count = count + 1 end
    end
    return count
end

local function owned_count(dex)
    local count = 0
    for _, owned in pairs(dex.owned) do
        if owned then count = count + 1 end
    end
    return count
end

local function continue_box(data)
    if data == nil then return NULL end
    local hours = math.max(0, math.min(255, data.playTime.hours))
    local minutes = math.max(0, math.min(59, data.playTime.minutes))
    local badges, dex
    if data.questFlags then
        badges = 0
        for _, id in ipairs(BADGE_IDS) do
            if data.questFlags[id] then badges = badges + 1 end
        end
        dex = owned_count(data.pokedex)
    else
        badges = badge_count(data.badges)
        dex = data.pokedexOwned
    end
    return {
        PLAYER = data.title.playerName,
        BADGES = string.format("%2d", badges),
        ["POKéDEX"] = string.format("%3d", dex),
        TIME = string.format("%3d:%02d", hours, minutes),
    }
end

local function player_menu(loaded, metadata)
    local labels = {}
    local function add(text) labels[#labels + 1] = text end
    if loaded then
        add("CONTINUE")
        add("NEW GAME")
        add("OPTION")
    else
        add("NEW GAME")
        add("OPTION")
    end
    if metadata.reason == "recoverable-candidate" then
        add("RECOVER SAVE")
    elseif loaded and (metadata.hasCorruption or metadata.pendingCandidate) then
        add("REPAIR SAVE")
    end
    if metadata.proposalAvailable then add("RECOVER NEW SAVE") end
    if metadata.backupPublished then add("RESTORE BACKUP") end
    if metadata.backupCandidate then add("RESTORE CANDIDATE") end
    return labels
end

local PROMPTS = {
    newGame = "Start a new adventure?\nOn SAVE, old save files will be kept as a backup before replacement.",
    recovery = "Recover this save? Current save files will first be kept as a backup.",
    recovered = "Your save has been recovered.",
    notRecovered = "The save could not be recovered.",
    notOpened = "The save could not be opened.",
    notStarted = "The new adventure could not be started.",
}

local function view_of(store)
    local data, metadata = store:load()
    local loaded = data ~= nil
    local total, counts, first, last = 0, {}, NULL, NULL
    local champion, rematch, party_count, hall_count = NULL, NULL, 0, 0
    local location = NULL
    local adventure_id = NULL
    if data ~= nil then
        if data.questFlags then
            local ids = {}
            for id, value in pairs(data.questFlags) do
                local name = type(id) == "string" and id:match("^qualification:(.+)$")
                if value and name then ids[#ids + 1] = name end
            end
            table.sort(ids)
            adventure_id = ids[1] or NULL
        else
            adventure_id = data.id
        end
        location = {zone_id = data.location.zone_id, x = data.location.x, y = data.location.y}
        party_count = data.party.members and #data.party.members or #data.party
        for box, row in ipairs(data.storage.boxes) do
            counts[box] = #row
            total = total + #row
            for _, mon_record in ipairs(row) do
                local shown = {
                    box = box, species = mon_record.species,
                    name = mon_record.name, level = mon_record.level,
                }
                if first == NULL then first = shown end
                last = shown
            end
        end
        local accepted = HallOfFame.normalize(data.hallOfFame)
        local teams = accepted.teams
        hall_count = #teams
        if teams[1] then champion = teams[1] end
        if teams[2] then rematch = teams[2] end
    else
        for box = 1, Storage.BOX_COUNT do counts[box] = 0 end
    end
    local files = {}
    for _, role in ipairs({"a", "b", "candidate"}) do
        local artifact = metadata.artifacts and metadata.artifacts[role] or {}
        local raw = read_file("adventure." .. role .. ".json")
        files[role] = {
            state = artifact.state or "missing",
            sequence = artifact.sequence or NULL,
            bytes = raw and #raw or 0,
        }
    end
    return {
        pid = pid(),
        menu = player_menu(loaded, metadata),
        prompts = PROMPTS,
        continueBox = continue_box(data),
        slot = metadata.slot or NULL,
        reason = metadata.reason or NULL,
        sequence = metadata.sequence or NULL,
        adventureId = adventure_id,
        hasCorruption = metadata.hasCorruption == true,
        pendingCandidate = metadata.pendingCandidate == true,
        proposalAvailable = metadata.proposalAvailable == true,
        backupPublished = metadata.backupPublished == true,
        backupCandidate = metadata.backupCandidate == true,
        partyCount = party_count,
        storageCount = total,
        boxCounts = counts,
        firstStored = first,
        lastStored = last,
        hallTeamCount = hall_count,
        championTeam = champion,
        rematchTeam = rematch,
        location = location,
        files = files,
    }
end

local function emit(value)
    io.stdout:write(encode(value), "\n")
end

local function file_snapshot()
    return {
        a = read_file("adventure.a.json") or false,
        b = read_file("adventure.b.json") or false,
        candidate = read_file("adventure.candidate.json") or false,
    }
end

local function same_snapshot(left, right)
    return left.a == right.a and left.b == right.b and left.candidate == right.candidate
end

local lorelei_deps_cache

local function lorelei_dependencies()
    if lorelei_deps_cache then return lorelei_deps_cache end
    if playdate == nil then
        playdate = {file = {kFileRead = 3}, graphics = {}, datastore = {}}
        function playdate.file.open(path)
            local full = path
            if path:sub(1, 1) ~= "/" then full = repo .. "/Source/" .. path end
            local handle = io.open(full, "rb")
            if not handle then return nil end
            local data = handle:read("a") or ""
            handle:close()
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
    end
    import("world/sourceMaps")
    import("world/tileRegistry")
    import("world/zone")
    import("world/importedMaps")
    import("game/shippedDataPolicy")
    import("game/sourceEventHandlers")
    import("game/sourceEvents")
    import("world/sourceActors")
    import("data/ceruleanContent")
    import("game/endgameStory")
    import("game/saves")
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
    local policy = {sliceZones = {}}
    for _, name in ipairs(SourceMaps.names()) do
        policy.sliceZones[SourceMaps._liveEntry(name).id] = true
    end
    local function resolve(location, world)
        return WorldDeltas.resolveLocation(location, world, policy)
    end
    local game = {
        getSessionDependencies = function()
            return {
                itemDefinitions = ItemData.definitions,
                validateWorld = WorldDeltas.validate,
                validateActors = SourceActors.validate,
                hiddenActors = SourceActors.hidden,
                resolveLocation = resolve,
                resolvePlayerLocation = resolve,
            }
        end,
    }
    GameSaves._installLegacyActors(game)
    lorelei_deps_cache = game:getSessionDependencies()
    assert(lorelei_deps_cache.legacyActors == SourceActors.legacyStay, "legacy STAY proof missing")
    return lorelei_deps_cache
end

local function lorelei_store()
    return SessionCodec.store("adventure", lorelei_dependencies(), filesystem())
end

local function lorelei_fixture()
    return assert(read_any(repo .. "/tools/fixtures/lorelei-1337/adventure.a.json"), "lorelei fixture missing")
end

local function clone_table(value)
    if type(value) ~= "table" then return value end
    local out = {}
    for key, item in pairs(value) do out[key] = clone_table(item) end
    return out
end

local commands = {}

function commands.save(name)
    emit(save_session(name))
end

function commands.save_session(name)
    emit(save_session(name))
end

function commands.observe()
    emit(view_of(session_store()))
end

function commands.observe_session()
    emit(view_of(session_store()))
end

function commands.continue_session(name)
    name = name or "full"
    local build = assert(session_builders[name], "unknown session " .. tostring(name))
    local store = session_store()
    local loaded, metadata = SessionCodec.load(store, session_dependencies())
    local view = view_of(store)
    if not loaded then
        emit({
            equal = false,
            field = metadata and (metadata.error or metadata.reason) or "load-failed",
            view = view,
            pid = pid(),
        })
        return
    end
    local actual = session_projection(loaded)
    local field = diff_at("session", session_projection(build()), actual)
    emit({
        equal = field == nil,
        field = field or NULL,
        session = session_summary(actual),
        view = view,
        pid = pid(),
    })
end

function commands.corrupt(role)
    assert(role == "a" or role == "b" or role == "candidate", "role required")
    local relative = "adventure." .. role .. ".json"
    local data = assert(read_file(relative), "missing slot")
    assert(#data > 0)
    write_file(relative, data:sub(1, -2) .. string.char(data:byte(#data) ~ 0xff))
    emit({ok = true, role = role, pid = pid()})
end

function commands.new_game(name)
    local build = assert(session_builders[name], "unknown session " .. tostring(name))
    local store = session_store()
    local before = file_snapshot()
    local ticket, problem = store:prepareReplacement()
    if not ticket then
        emit({snapshotUnchanged = false, ok = false, reason = problem and problem.reason or "no-ticket", pid = pid()})
        return
    end
    local unchanged = same_snapshot(before, file_snapshot())
    local data, reason = SessionCodec.encode(build(), GATE)
    if not data then
        emit({snapshotUnchanged = unchanged, ok = false, reason = reason, pid = pid()})
        return
    end
    local ok, meta = store:replace(data, ticket)
    emit({
        snapshotUnchanged = unchanged,
        ok = ok == true,
        reason = meta and meta.reason or NULL,
        slot = meta and meta.slot or NULL,
        sequence = meta and meta.sequence or NULL,
        view = view_of(store),
        pid = pid(),
    })
end

function commands.recover(source)
    local store = session_store()
    local ok, meta = store:recover(source)
    emit({
        ok = ok == true,
        reason = meta and meta.reason or NULL,
        slot = meta and meta.slot or NULL,
        sequence = meta and meta.sequence or NULL,
        view = view_of(store),
        pid = pid(),
    })
end

function commands.seed_lorelei()
    local fixture = lorelei_fixture()
    write_file("adventure.a.json", fixture)
    local deps = lorelei_dependencies()
    local loaded, metadata = SessionCodec.load(lorelei_store(), deps)
    if not loaded then
        emit({ok = false, reason = metadata and (metadata.error or metadata.reason) or "load-failed", pid = pid()})
        return
    end
    assert(loaded:inventory():credit(1))
    local ok, meta = SessionCodec.save(lorelei_store(), loaded, GATE)
    emit({
        ok = ok == true,
        reason = meta and (meta.error or meta.reason) or NULL,
        slot = meta and meta.slot or NULL,
        sequence = meta and meta.sequence or NULL,
        money = loaded:inventory():money(),
        pid = pid(),
    })
end

local function lorelei_fields(session)
    local actor = session:actorData().actors[1]
    local party = {}
    for index, mon in ipairs(session:party():members()) do
        local moves = {}
        for move_index, key in ipairs(mon.moves) do moves[move_index] = key end
        party[index] = {species = mon.species, name = mon.name, level = mon.level, moves = moves}
    end
    return {
        playerName = session:title().playerName,
        rivalName = session:title().rivalName,
        money = session:inventory():money(),
        partyCount = session:party():count(),
        storageCount = (function()
            local total = 0
            for box = 1, Storage.BOX_COUNT do total = total + session:storage():count(box) end
            return total
        end)(),
        party = party,
        location = session:location(),
        actor = actor and {
            id = actor.id, x = actor.x, y = actor.y, phase = actor.phase, delay = actor.delay_left,
        } or NULL,
    }
end

function commands.continue_lorelei()
    local deps = lorelei_dependencies()
    local store = lorelei_store()
    local loaded, metadata = SessionCodec.load(store, deps)
    local view = view_of(store)
    if not loaded then
        emit({
            equal = false,
            field = metadata and (metadata.error or metadata.reason) or "load-failed",
            view = view,
            pid = pid(),
        })
        return
    end
    local payload = json.decode(json.decode(lorelei_fixture()).payload)
    local pristine, pristine_reason = SessionCodec.decode(payload, deps)
    if not pristine then
        emit({equal = false, field = pristine_reason, view = view, pid = pid()})
        return
    end
    local field = diff_at("session", lorelei_fields(pristine), lorelei_fields(loaded))
    local legacy = clone_table(payload)
    local delayed = legacy.worldMotion.actors.actors[1]
    delayed.phase = "delay"
    delayed.x, delayed.y = 7, 3
    delayed.origin_x, delayed.origin_y, delayed.target_x, delayed.target_y = 7, 3, 7, 3
    delayed.delay_raw, delayed.delay_left = 37, 6
    local migrated, migrate_reason = SessionCodec.decode(legacy, deps)
    local stay = NULL
    if migrated then
        local actor = migrated:actorData().actors[1]
        stay = {x = actor.x, y = actor.y, phase = actor.phase, delay = actor.delay_left}
    end
    local plan = SourceEvents.plan("pokered:LORELEIS_ROOM:objects:1", {
        flags = loaded:flags().quest,
        trainers = loaded:flags().trainers,
        items = {},
        can_add = {},
        intro = loaded:getIntro().stage,
    })
    emit({
        equal = field == nil and migrated ~= nil,
        field = field or (migrated and NULL or migrate_reason),
        session = lorelei_fields(loaded),
        stay = stay,
        fight = plan and plan.status or NULL,
        view = view,
        pid = pid(),
    })
end

function commands.refuse_lorelei()
    local deps = lorelei_dependencies()
    local store = lorelei_store()
    local loaded, metadata = SessionCodec.load(store, deps)
    if not loaded then
        emit({ok = false, reason = metadata and (metadata.error or metadata.reason) or "load-failed", pid = pid()})
        return
    end
    local ok, meta = SessionCodec.save(store, loaded, GATE)
    emit({
        ok = ok == true,
        reason = meta and (meta.reason or meta.error) or NULL,
        pid = pid(),
    })
end

function commands.seed_and_stall()
    local first = save_session("older")
    assert(first.ok, first.reason)
    local second = save_session("newer")
    assert(second.ok, second.reason)
    local ready = assert(io.open(root .. "/READY", "w"))
    ready:write(string.format("%d\n", pid()))
    ready:close()
    stall_candidate = true
    local data, reason = SessionCodec.encode(build_interrupted_session(), GATE)
    assert(data, reason)
    session_store():save(data)
    error("stall returned")
end

local function main()
    local fn = commands[command]
    if command == "new-game" then fn = commands.new_game end
    if command == "seed-and-stall" then fn = commands.seed_and_stall end
    if command == "save-session" then fn = commands.save_session end
    if command == "observe-session" then fn = commands.observe_session end
    if command == "continue-session" then fn = commands.continue_session end
    if command == "seed-lorelei" then fn = commands.seed_lorelei end
    if command == "continue-lorelei" then fn = commands.continue_lorelei end
    if command == "refuse-lorelei" then fn = commands.refuse_lorelei end
    assert(fn, "unknown command " .. command)
    fn(arg[3], arg[4])
end

local ok, problem = pcall(main)
if not ok then
    io.stderr:write(tostring(problem), "\n")
    os.exit(1)
end
