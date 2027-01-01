import "domain/decimalInteger"

-- Protocol v1. One request at a time; every outcome belongs to one build/session/id.
Harness = { beforeFrame = function() end, afterFrame = function() end, isQuiescent = false }
if not playdate.isSimulator or not HarnessBuild.enabled then return end

-- The SDK file table stays full when a closed handle is still waiting on
-- collection. One more open then fails with "Too many open files".
-- data/sourceMapCache/tiles.json is about 199 KiB. readSourcePrefix asks
-- file:read for 262144 bytes, and the simulator takes that request as one
-- block. On pool 16645684 that hole is sometimes gone when kanto-scenes
-- starts, before createZone. Read 8 KiB at a time and concatenate once.
-- The string kept afterwards is still the file. Do not raise MallocPoolSize
-- to make the 256 KiB read fit. Remove the split when the catalogue read
-- no longer asks for more bytes than the file.
local rawFileOpen <const> = playdate.file.open
local CATALOGUE_READ <const> = 8192

local function readInChunks(file, nbytes)
    if type(nbytes) ~= "number" or nbytes <= CATALOGUE_READ then
        return file:read(nbytes)
    end
    local parts = {}
    local total = 0
    local left = nbytes
    while left > 0 do
        local n = left > CATALOGUE_READ and CATALOGUE_READ or left
        local chunk, info = file:read(n)
        if type(chunk) ~= "string" or #chunk == 0 then
            if total == 0 then return nil, info end
            break
        end
        parts[#parts + 1] = chunk
        total = total + #chunk
        left = left - #chunk
        if #chunk < n then break end
    end
    local text = table.concat(parts)
    for i = 1, #parts do parts[i] = nil end
    collectgarbage("collect")
    return text, total
end

local function chunkedCatalogue(file)
    local proxy = {}
    function proxy:read(nbytes)
        return readInChunks(file, nbytes)
    end
    function proxy:close()
        return file:close()
    end
    function proxy:readline()
        return file:readline()
    end
    function proxy:seek(offset, whence)
        return file:seek(offset, whence)
    end
    function proxy:tell()
        return file:tell()
    end
    function proxy:write(...)
        return file:write(...)
    end
    return proxy
end

playdate.file.open = function(path, mode)
    local file, err = rawFileOpen(path, mode)
    if not file then
        local message = tostring(err):lower()
        if message:find("open file", 1, true) or message:find("too many", 1, true) then
            collectgarbage("collect")
            file, err = rawFileOpen(path, mode)
        end
    end
    if file and type(path) == "string" and path:find("sourceMapCache/tiles.json", 1, true) then
        return chunkedCatalogue(file)
    end
    if file then return file end
    return nil, err
end

local config = HarnessBuild
local tick, request, commands, index, started, complete, failure = 0, nil, nil, 1, 0, false, nil
local contractResultPublished = false
local entries, seen = {}, {}
local transitions = {}
-- A command result is about a kibibyte of tables. Holding every one until
-- finish() grew the heap by 2.125 KiB on each Pallet-Center round trip, and
-- that floor survived releaseDepartingWorld plus two full collections.
-- The protocol still wants one result per command, so each result is spilled
-- as soon as it is scored and only the latest stays live for the final snapshot.
local RESULT_LOG <const> = "command-results.jsonl"
local resultLog
local function resetResultLog()
    if resultLog then
        pcall(function() resultLog:close() end)
        resultLog = nil
    end
    if playdate.file.exists(RESULT_LOG) then playdate.file.delete(RESULT_LOG) end
end
local function spillEntry(entry)
    local encoded = json.encode(entry)
    if not resultLog then
        resultLog = assert(playdate.file.open(RESULT_LOG, playdate.file.kFileAppend), "command result log")
    end
    resultLog:write(tostring(#encoded) .. "\n" .. encoded)
    entries = { entry }
    return entry
end
local function loadSpilledEntries()
    if resultLog then
        pcall(function() resultLog:close() end)
        resultLog = nil
    end
    local file = playdate.file.open(RESULT_LOG, playdate.file.kFileRead)
    if not file then return entries end
    local loaded = {}
    while true do
        local header = file:readline()
        if not header or header == "" then break end
        local size = tonumber(header)
        if not size or size < 1 then break end
        local encoded = file:read(size)
        if type(encoded) ~= "string" or #encoded ~= size then break end
        local ok, value = pcall(json.decode, encoded)
        if not ok or type(value) ~= "table" then break end
        loaded[#loaded + 1] = value
    end
    file:close()
    return #loaded > 0 and loaded or entries
end
-- Opening trace.jsonl on every frame can sit in the allocator once a live
-- city has fragmented the pool, and the frame never returns. One handle is
-- opened while the boot heap still has a hole, then reused.
local traceFile
local watched = setmetatable({}, { __mode = "k" })
local function watch(machine, scope)
    if not machine or watched[machine] then return end
    watched[machine] = true
    machine:on("changed", function(kind, from, to)
        transitions[#transitions + 1] = { tick = tick, scope = scope, kind = kind, from = from, to = to,
            time_ms = playdate.getCurrentTimeMilliseconds() }
    end)
end
local function watchMachines(game)
    watch(game.machine, "root")
    watch(game.machine:get("overworld").sub, "overworld")
    local battle = game.machine:get("battle").battle
    if battle then watch(battle.machine, "battle") end
end
local function envelope(value)
    value.protocol = config.protocol
    value.build_id = config.build_id
    value.session_id = config.session_id
    value.tick = tick
    value.time_ms = playdate.getCurrentTimeMilliseconds()
    return value
end
local SHA256_K <const> = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2,
}
local function sha256Rotr(x, n)
    return ((x >> n) | (x << (32 - n))) & 0xffffffff
end
local function sha256New()
    return {
        h = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19},
        block = {},
        bytes = 0,
    }
end
local function sha256Compress(state, block)
    local w = {}
    for i = 1, 16 do
        local offset = (i - 1) * 4
        w[i] = ((block[offset + 1] << 24) | (block[offset + 2] << 16) | (block[offset + 3] << 8) | block[offset + 4]) & 0xffffffff
    end
    for i = 17, 64 do
        local earlier = w[i - 15]
        local s0 = sha256Rotr(earlier, 7) ~ sha256Rotr(earlier, 18) ~ (earlier >> 3)
        earlier = w[i - 2]
        local s1 = sha256Rotr(earlier, 17) ~ sha256Rotr(earlier, 19) ~ (earlier >> 10)
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) & 0xffffffff
    end
    local a, b, c, d, e, f, g, h = table.unpack(state.h)
    for i = 1, 64 do
        local s1 = sha256Rotr(e, 6) ~ sha256Rotr(e, 11) ~ sha256Rotr(e, 25)
        local ch = (e & f) ~ ((~e) & g)
        local temp1 = (h + s1 + ch + SHA256_K[i] + w[i]) & 0xffffffff
        local s0 = sha256Rotr(a, 2) ~ sha256Rotr(a, 13) ~ sha256Rotr(a, 22)
        local maj = (a & b) ~ (a & c) ~ (b & c)
        local temp2 = (s0 + maj) & 0xffffffff
        h, g, f, e, d, c, b, a = g, f, e, (d + temp1) & 0xffffffff, c, b, a, (temp1 + temp2) & 0xffffffff
    end
    local hash = state.h
    hash[1] = (hash[1] + a) & 0xffffffff
    hash[2] = (hash[2] + b) & 0xffffffff
    hash[3] = (hash[3] + c) & 0xffffffff
    hash[4] = (hash[4] + d) & 0xffffffff
    hash[5] = (hash[5] + e) & 0xffffffff
    hash[6] = (hash[6] + f) & 0xffffffff
    hash[7] = (hash[7] + g) & 0xffffffff
    hash[8] = (hash[8] + h) & 0xffffffff
end
local function sha256Update(state, data)
    local block = state.block
    for i = 1, #data do
        block[#block + 1] = data:byte(i)
        if #block == 64 then
            sha256Compress(state, block)
            state.block = {}
            block = state.block
        end
    end
    state.bytes = state.bytes + #data
end
local function sha256Finish(state)
    local bits = state.bytes * 8
    sha256Update(state, string.char(0x80))
    while (#state.block % 64) ~= 56 do sha256Update(state, "\0") end
    local length = {}
    for i = 8, 1, -1 do
        length[i] = string.char(bits & 0xff)
        bits = bits >> 8
    end
    sha256Update(state, table.concat(length))
    local out = {}
    for _, word in ipairs(state.h) do out[#out + 1] = string.format("%08x", word) end
    return table.concat(out)
end
local function hashFile(path)
    local file = assert(playdate.file.open(path, playdate.file.kFileRead), "reply hash")
    local state = sha256New()
    while true do
        local chunk = file:read(256)
        if type(chunk) ~= "string" or #chunk == 0 then break end
        sha256Update(state, chunk)
    end
    file:close()
    return sha256Finish(state)
end
local function publish(path, value)
    local temporary = path .. ".tmp"
    local file = assert(playdate.file.open(temporary, playdate.file.kFileWrite))
    json.encodeToFile(file, false, envelope(value))
    file:close()
    local digestTemporary = path .. ".sha256.tmp"
    local digestFile = assert(playdate.file.open(digestTemporary, playdate.file.kFileWrite))
    digestFile:write(hashFile(temporary) .. "\n")
    digestFile:close()
    -- Digest first. A reader that sees the new body also sees its checksum.
    assert(playdate.file.rename(digestTemporary, path .. ".sha256"))
    assert(playdate.file.rename(temporary, path))
end
-- Protocol-v1 value extension; never changes the process-global JSON codec.
local INTEGER_TAG <const> = "__harness_int32_v1"
local INTEGER_PREFIX <const> = "__harness_int32"
local EXACT_SMALL_LIMIT <const> = 16777216
local function wireAssert(condition, message)
    assert(condition, "integer-wire: " .. message)
end

-- Only inspect string keys/container boundaries. SDK JSON remains responsible
-- for parsing all values. Raw shape checks retain fields its null handling may
-- otherwise erase, and detect duplicate reserved fields before any actions.
local function reservedShapes(wire)
    local stack, count, i = {}, 0, 1
    while i <= #wire do
        local character = wire:sub(i, i)
        if character == "{" or character == "[" then
            stack[#stack + 1] = { object = character == "{", keys = 0, reserved = 0 }
        elseif character == "}" or character == "]" then
            local current = table.remove(stack)
            wireAssert(current ~= nil, "unbalanced wire containers")
            if current.reserved > 0 then
                wireAssert(current.object and current.reserved == 1 and current.keys == 1, "reserved tag must be a singleton object")
                count = count + 1
            end
        elseif character == '"' then
            local start, closed = i, false
            i = i + 1
            while i <= #wire do
                local nextCharacter = wire:sub(i, i)
                if nextCharacter == "\\" then i = i + 2
                elseif nextCharacter == '"' then closed = true; break
                else i = i + 1 end
            end
            wireAssert(closed, "unterminated wire string")
            local look = i + 1
            while look <= #wire and wire:sub(look, look):match("%s") do look = look + 1 end
            if wire:sub(look, look) == ":" then
                local current = stack[#stack]
                wireAssert(current and current.object, "wire key outside an object")
                current.keys = current.keys + 1
                local holder = json.decode('{"key":' .. wire:sub(start, i) .. '}')
                local key = holder.key
                if type(key) == "string" and key:sub(1, #INTEGER_PREFIX) == INTEGER_PREFIX then
                    wireAssert(key == INTEGER_TAG, "unknown reserved tag version")
                    current.reserved = current.reserved + 1
                end
            end
        end
        i = i + 1
    end
    wireAssert(#stack == 0, "unbalanced wire containers")
    return count
end
local function decodeIntegerValues(value)
    local kind = type(value)
    if kind == "number" then
        wireAssert(value == value and value > -math.huge and value < math.huge, "nonfinite numeric scalar")
        wireAssert(value > -EXACT_SMALL_LIMIT and value < EXACT_SMALL_LIMIT, "untagged numeric scalar at float32 precision boundary")
        return value, 0
    end
    if kind ~= "table" then return value, 0 end
    local reserved, fields = nil, 0
    for key in pairs(value) do
        fields = fields + 1
        if type(key) == "string" and key:sub(1, #INTEGER_PREFIX) == INTEGER_PREFIX then
            wireAssert(key == INTEGER_TAG and reserved == nil, "unknown or duplicate reserved tag")
            reserved = key
        end
    end
    if reserved then
        wireAssert(fields == 1, "reserved tag must be a singleton object")
        local decoded, problem = DecimalInteger.decode(value[reserved])
        wireAssert(decoded ~= nil and math.type(decoded) == "integer", "invalid signed-int32 tag: " .. tostring(problem))
        return decoded, 1
    end
    local result, count = {}, 0
    for key, item in pairs(value) do
        local decoded, found = decodeIntegerValues(item)
        result[key], count = decoded, count + found
    end
    return result, count
end
local function decodeIntegerWire(value, wire)
    local expected = reservedShapes(wire)
    local decoded, actual = decodeIntegerValues(value)
    wireAssert(actual == expected, "reserved tag was erased or malformed during SDK decoding")
    return decoded
end
local function seedInteger(value)
    if type(value) == "string" then
        local decoded, problem = DecimalInteger.decode(value)
        assert(decoded ~= nil, "invalid seed integer text: " .. tostring(problem))
        return decoded
    end
    assert(type(value) == "number", "seed requires an integer")
    -- Small JSON numbers have no integer/float subtype on the wire. Accept only
    -- a provably exact integral value; Python rejects float seed inputs before
    -- publication. The recursive decoder already refused the unsafe boundary.
    local normalized = math.tointeger(value)
    assert(normalized ~= nil and normalized >= DecimalInteger.MIN and normalized <= DecimalInteger.MAX, "seed requires a native signed-int32 integer")
    return normalized
end

local function read(path)
    if not playdate.file.exists(path) then return nil end
    local file = playdate.file.open(path, playdate.file.kFileRead)
    if not file then return { malformed = true } end
    local wire = file:read(playdate.file.getSize(path))
    file:close()
    local ok, value = pcall(json.decode, wire)
    playdate.file.delete(path)
    if not ok or type(value) ~= "table" then return { malformed = true } end
    return value, wire
end

local function identity(value)
    return value.protocol == config.protocol and value.build_id == config.build_id and value.session_id == config.session_id
end
local function safeName(value)
    return type(value) == "string" and value:match("^[%w_-]+$") ~= nil and #value < 100
end
local function integer(value, low, high)
    return tonumber(value) and tonumber(value) % 1 == 0 and tonumber(value) >= low and tonumber(value) <= high
end
local dirs = { up = true, down = true, left = true, right = true }
local buttons = { a = true, b = true, up = true, down = true, left = true, right = true }
local statuses = { none = true, burn = true, poison = true, badPoison = true, paralyze = true, sleep = true, freeze = true }
local function adjustedBattler(mon, values, side)
    local hp = values[side .. "_hp"]
    assert(hp == nil or (integer(hp,1,mon.maxHP)), "fixture HP exceeds maxHP")
    local pp = values[side .. "_pp"] or {}
    for key, amount in pairs(pp) do
        assert(mon:hasMove(key) and integer(amount,0,moveData[key].maxPP), "invalid known-move PP adjustment")
    end
    local requested = values[side .. "_status"]
    local status = requested == "none" and nil or requested or mon.status
    if requested == "none" then status = nil end
    local turns, duration = mon.statusTurns, mon.sleepDuration
    if requested then turns, duration = 0, 0 end
    if values[side .. "_status_turns"] ~= nil then turns = values[side .. "_status_turns"] end
    if values[side .. "_sleep_duration"] ~= nil then duration = values[side .. "_sleep_duration"]
    elseif requested == "sleep" then duration = turns end
    if status == "sleep" then
        assert(integer(duration,1,3) and integer(turns,0,duration), "sleep adjustment needs a valid original duration")
    else
        assert(turns == 0 and duration == 0, "non-sleep adjustment must clear both counters")
    end
    return {hp=hp or mon.hp,pp=pp,status=status,statusTurns=turns,sleepDuration=duration}
end
local function normalize(value)
    if type(value) == "string" then
        local parts = {}
        for part in value:gmatch("%S+") do parts[#parts + 1] = part end
        value = { op = parts[1], args = {} }
        for i = 2, #parts do value.args[#value.args + 1] = parts[i] end
    end
    assert(type(value) == "table" and type(value.op) == "string", "command object/op required")
    local op, args = value.op, value.args or {}
    assert(type(args) == "table", "args must be an array")
    local valid = false
    if op == "assert" or op == "await" then
        valid = type(value.path) == "string" and value.equals ~= nil
        if value.frames ~= nil then valid = valid and integer(value.frames, 1, 18000) end
    elseif op == "observe" then
        valid = #args == 1 and (args[1] == "owners" or args[1] == "validate" or args[1] == "purity"
            or args[1] == "saved" or args[1] == "loaded"
            or args[1] == "vermilion-owners" or args[1] == "vermilion-collection"
            or args[1] == "midgame-owners" or args[1] == "midgame-state"
            or type(args[1]) == "string" and args[1]:match("^midgame%-owners:[%w_]+$") ~= nil
            or args[1] == "vermilion-encounter-terrain" or args[1] == "vermilion-aide-fixture"
            or args[1] == "vermilion-daycare" or args[1] == "vermilion-world")
    elseif op == "fixture" then
        local options = value.options or {}
        assert(type(options) == "table", "fixture options required")
        if options.seed ~= nil then
            assert(type(options.seed) == "number", "fixture seed requires an integer number")
            options.seed = seedInteger(options.seed)
        end
        assert(options.zone == nil or WorldDeltas.describeZone(options.zone), "unknown fixture zone")
        assert(options.intro == nil or options.intro == "skip" or options.intro == "reset", "invalid fixture intro")
        if options.player_pokemon then
            local mon = options.player_pokemon
            assert(type(mon) == "table" and pokemonData[mon.species]
                and type(mon.level) == "number" and integer(mon.level, 1, 100), "invalid player Pokemon fixture")
        end
        if options.grant_xp then
            local xp = options.grant_xp
            assert(type(xp) == "table" and ((xp.amount == nil) ~= (xp.to_level == nil)),
                "XP fixture requires exactly one of amount/to_level")
            assert(xp.amount == nil or (type(xp.amount) == "number" and integer(xp.amount, 0, 1000000)), "invalid XP amount")
            assert(xp.to_level == nil or (type(xp.to_level) == "number" and integer(xp.to_level, 1, 100)), "invalid XP target level")
        end
        if options.adjust_battle then
            for key in pairs(options) do assert(key == "adjust_battle", "battle adjustment cannot also reset session fields") end
            assert(type(options.adjust_battle) == "table", "battle adjustment object required")
            local hp = options.adjust_battle
            for key in pairs(hp) do
                local side, field = tostring(key):match("^(%a+)_(.+)$")
                assert((side == "player" or side == "enemy")
                    and (field == "hp" or field == "pp" or field == "status" or field == "status_turns" or field == "sleep_duration"),
                    "unknown battle adjustment field")
            end
            assert(hp.player_hp == nil or (type(hp.player_hp) == "number" and integer(hp.player_hp, 1, 9999)), "invalid player fixture hp")
            assert(hp.enemy_hp == nil or (type(hp.enemy_hp) == "number" and integer(hp.enemy_hp, 1, 9999)), "invalid enemy fixture hp")
            for _, side in ipairs({"player", "enemy"}) do
                local pp, status, turns = hp[side .. "_pp"], hp[side .. "_status"], hp[side .. "_status_turns"]
                if pp ~= nil then
                    assert(type(pp) == "table", "PP fixture must be an object")
                    for key, amount in pairs(pp) do
                        assert(moveData[key] and type(amount) == "number" and integer(amount, 0, moveData[key].maxPP), "invalid fixture PP")
                    end
                end
                assert(status == nil or statuses[status], "invalid fixture status")
                assert(turns == nil or (type(turns) == "number" and integer(turns, 0, 3)), "invalid fixture status turns")
                assert(turns == nil or status == nil or status == "sleep" or turns == 0, "only sleep may have a positive counter")
                local duration = hp[side .. "_sleep_duration"]
                assert(duration == nil or (type(duration) == "number" and integer(duration,0,3)), "invalid original sleep duration")
            end
        end
        if options.entry ~= nil then
            assert(type(options.entry) == "table", "fixture entry object required")
            for key in pairs(options.entry) do assert(key == "x" or key == "y" or key == "facing", "unknown fixture entry field") end
            local zone = WorldDeltas.describeZone(options.zone or "reds_house_2f")
            assert(integer(options.entry.x, 0, zone.width - 1) and integer(options.entry.y, 0, zone.height - 1), "invalid fixture entry")
            assert(options.entry.facing == nil or dirs[options.entry.facing], "invalid fixture facing")
        end
        HarnessFixtures.validate(options)
        valid = true
    elseif op == "move" then valid = dirs[args[1]] and (#args == 1 or integer(args[2], 1, 1000))
    elseif op == "face" then valid = dirs[args[1]] and #args == 1
    elseif op == "press" or op == "hold" or op == "release" then valid = buttons[args[1]] and #args == 1
    elseif op == "mash" then valid = buttons[args[1]] and integer(args[2], 1, 1000) and (#args == 2 or integer(args[3], 1, 1000))
    elseif op == "wait" then valid = integer(args[1], 1, 18000) and #args == 1
    elseif op == "shot" or op == "dumpimg" then valid = safeName(args[1]) and #args == 1
    elseif op == "record" then valid = safeName(args[1]) and integer(args[2], 1, 18000) and #args == 2
    elseif op == "encounters" then valid = (args[1] == "on" or args[1] == "off") and #args == 1
    elseif op == "debug" then valid = (args[1] == "open" or args[1] == "close") and #args == 1
    elseif op == "intro" then valid = (args[1] == "skip" or args[1] == "reset" or args[1] == "status") and #args == 1
    elseif op == "seed" then
        assert(#args == 1, "seed requires exactly one argument")
        args[1] = assert(DecimalInteger.encode(seedInteger(args[1])))
        valid = true
    elseif op == "battle" then valid = pokemonData[args[1]] and integer(args[2], 1, 100) and #args == 2
    elseif op == "warp" then valid = integer(args[1], 0, 10000) and integer(args[2], 0, 10000) and #args == 2
    elseif op == "switchzone" then valid = #args == 1 and WorldDeltas.describeZone(args[1]) ~= nil
    elseif op == "contracts" or op == "catalog" then
        valid = #args == 0 or (#args == 1 and type(args[1]) == "string"
            and args[1]:match("^[%w_%-]+$") ~= nil)
    elseif op == "snapshot" or op == "gamestate" or op == "state" or op == "pokemon"
        or op == "dismiss" or op == "atlas" or op == "quiesce" then
        valid = #args == 0
    end
    assert(valid, "invalid command: " .. op)
    assert(value.expect == nil or value.expect == "blocked" or value.expect == "interrupted" or value.expect == "edge-door" or value.expect == "ok", "invalid expected outcome")
    value.parts = { op }
    for _, arg in ipairs(args) do value.parts[#value.parts + 1] = tostring(arg) end
    return value
end
-- Nonterminal history barrier. Only the opted-in private journey build uses it.
local historyPause
function Harness.historyWaiting()
    if not historyPause then return false end
    local ack = read("journey-history-ack.json")
    if not ack then return true end
    assert(identity(ack) and ack.id == historyPause.id and ack.tick == historyPause.tick
        and (not historyPause.startup_stage or (ack.startup_stage == historyPause.startup_stage
            and ack.generation == historyPause.generation and ack.history_startup_version == config.history_startup_version)),
        "foreign history acknowledgement")
    -- read() consumes the acknowledgement; only the pause publication remains.
    assert(playdate.file.delete("journey-history-pause.json"))
    historyPause = nil
    return false
end

-- Called only by the identified private entry after the real title presentation
-- yield. No diagnostics snapshot: overworld/battle are not registered yet.
local startupPaused = false
function Harness.pauseStartup(game)
    assert(config.history_clear and config.history_startup_version == 1 and not startupPaused,
        "invalid or repeated startup history barrier")
    startupPaused = true
    local ok, problem = pcall(function()
        local startup = read("journey-startup-request.json")
        assert(startup and identity(startup) and type(startup.id) == "string"
            and startup.id:match("^startup%-%x+$") and #startup.id == 40
            and integer(startup.generation, 1, 8) and startup.history_startup_version == 1,
            "foreign startup history request")
        local title = game.machine:get("title")
        local input = Autopilot.inputSnapshot()
        assert(game.machine:getCurrent() == "title" and game.machine:stackNames() == "title" and title.phase == "preparing"
            and not game.player and not request and tick == 0 and not Autopilot.isRecording()
            and #input.held == 0 and #input.pressed == 0 and #input.released == 0,
            "unsafe startup history boundary")
        historyPause = { id = startup.id, tick = tick, generation = startup.generation,
            history_startup_version = 1, startup_stage = "title-preparing" }
        publish("journey-history-pause.json", { id = startup.id, generation = startup.generation,
            history_startup_version = 1, startup_stage = "title-preparing", status = "startup",
            root = "title", stack = "title", title_phase = title.phase, player_present = false,
            injected_input = false, recording = false })
        while Harness.historyWaiting() do
            GameBootstrap.checkpoint()
        end
    end)
    if not ok then
        publish("runtime-error.json", { error = tostring(problem), startup_stage = "title-preparing" })
        error(problem, 0)
    end
end

local function finish(game, status, message)
    if traceFile then
        pcall(function() traceFile:close() end)
        traceFile = nil
    end
    local interruptedSnapshot
    if status == "cancelled" or status == "timeout" then
        interruptedSnapshot = HarnessDiagnostics.snapshot(game)
    end
    if status ~= "ok" then
        HarnessCapture.write("failure")
    end
    -- Explicit holds survive successful request boundaries until release.
    -- Errors, cancellation, timeout and quiescence always clear all input.
    Autopilot.resetControls(status == "ok" and not Harness.isQuiescent)
    -- Cancellation/timeout are whole-session barriers: old movement, door
    -- transitions, battle coroutines and timers cannot leak into a new request.
    if status == "cancelled" or status == "timeout" then
        HarnessFixtures.reset(game, { seed = 0 })
    end
    local last = entries[#entries]
    local finalSnapshot
    if status == "ok" and last and last.tick == tick then
        finalSnapshot = last.snapshot
    else
        finalSnapshot = HarnessDiagnostics.snapshot(game)
    end
    local safeHistory
    if config.history_clear then
        local input = Autopilot.inputSnapshot()
        local player = finalSnapshot.player or {}
        local title = finalSnapshot.title or {}
        local readyTitle = finalSnapshot.root == "title" and finalSnapshot.stack == "title"
            and title.phase == "menu" and title.menu and title.menu.active == true
            and player.present == false
        local exploring = finalSnapshot.root == "overworld" and finalSnapshot.overworld == "explore"
            and player.settled == true and not player.moving and not player.isJumping and not player.pendingEdgeDoor
        safeHistory = status == "ok" and not Harness.isQuiescent
            and (exploring or readyTitle)
            and #input.held == 0 and not Autopilot.isRecording()
        if safeHistory then
            historyPause = { id = request.id, tick = tick }
            publish("journey-history-pause.json", { id = request.id })
        end
    end
    local results = loadSpilledEntries()
    if status == "ok" and commands and #results ~= #commands then
        status = "error"
        message = "truncated command results"
    end
    publish("result.json", { id = request.id, status = status, error = message,
        history_paused = safeHistory,
        results = results, snapshot = finalSnapshot,
        interrupted_snapshot = (status == "cancelled" or status == "timeout") and interruptedSnapshot or nil,
        catalog = Autopilot.catalog, quiescent = Harness.isQuiescent,
        rng_data = RulesRNG.toData(),
        error_code = message and message:find("integer-wire:", 1, true) and "invalid-integer-wire" or nil })
    request, commands, complete, failure = nil, nil, false, nil
    entries = {}
    resetResultLog()
    Autopilot.catalog = nil
    -- Generational collection with step(1) does not major-collect a request
    -- graph that survived json.encodeToFile. Journey timings already dropped
    -- it. The full harness must too. Repeating the Viridian sleepy scene
    -- tenured each request's snapshots, and the Lua heap climbed with no
    -- live retainer (about 83 KiB a retrigger; the long loop reached 24.7 MiB).
    finalSnapshot, interruptedSnapshot, last = nil, nil, nil
    collectgarbage("collect")
end
local function poll(game)
    local incoming, wire = read("request.json")
    if not incoming then return end
    if not identity(incoming) then
        publish("rejected.json", { id = incoming.id or "invalid", status = "rejected", error = "malformed or wrong protocol/build/session" })
        return
    end
    if request then
        publish("rejected.json", { id = incoming.id, status = "rejected", error = "runtime busy" })
        return
    end
    request, entries, index, started = incoming, {}, 1, tick
    resetResultLog()
    local ok, problem = pcall(function()
        assert(safeName(incoming.id) and not seen[incoming.id], "invalid or duplicate request id")
        seen[incoming.id] = true
        incoming = decodeIntegerWire(incoming, wire)
        request = incoming
        assert(type(incoming.commands) == "table" and #incoming.commands > 0 and #incoming.commands <= 1000, "commands array required")
        assert(integer(incoming.max_frames, 1, 18000), "invalid max_frames")
        commands = {}
        for _, value in ipairs(incoming.commands) do commands[#commands + 1] = normalize(value) end
    end)
    if not ok then finish(game, "error", tostring(problem)) end
end

local scoreReplyGuarded = false
local function keepMissingScores()
    if scoreReplyGuarded or not KantoSynth or not playdate.file or not playdate.file.run then return end
    scoreReplyGuarded = true
    local run = playdate.file.run
    playdate.file.run = function(path, ...)
        if type(path) == "string" and path:sub(1, 12) == "audio/score/"
            and not (KantoScores and KantoScores[path:sub(13)]) then
            return
        end
        return run(path, ...)
    end
    local music = KantoSynth.music
    KantoSynth.music = function(name, keepJingle)
        if name and not (KantoScores and KantoScores[name]) then
            return
        end
        return music(name, keepJingle)
    end
end

function Harness.beforeFrame(game)
    tick = tick + 1
    HarnessCapture.tick, HarnessCapture.phase = tick - 1, "previous-completed-frame"
    watchMachines(game)
    Autopilot.beginFrame()
    local cancel = read("cancel.json")
    if cancel and request and identity(cancel) and cancel.id == request.id then
        finish(game, "cancelled", "owner cancelled request")
    end
    poll(game)
    if not request then return end
    if tick - started >= request.max_frames then finish(game, "timeout", "request frame limit"); return end
    local command = commands[index]
    if not command then return end
    command.started = command.started or tick
    local ok, problem = pcall(function()
        if command.op == "assert" or command.op == "await" then
            local actual = HarnessDiagnostics.lookup(HarnessDiagnostics.snapshot(game), command.path)
            complete = actual == command.equals
            if not complete and (command.op == "assert" or tick - command.started >= (command.frames or 300)) then
                error("assertion " .. command.path .. " expected " .. tostring(command.equals) .. " got " .. tostring(actual))
            end
        elseif command.op == "fixture" then
            Autopilot.resetControls()
            local options = command.options or {}
            if options.adjust_battle then
                local battle = game.machine:get("battle").battle
                assert(game.machine:is("battle") and battle, "battle adjustment requires a live battle")
                local values = options.adjust_battle
                -- Prepare both actual battlers before applying any mutation.
                local prepared = {}
                for _, side in ipairs({"player", "enemy"}) do
                    prepared[side] = adjustedBattler(battle[side],values,side)
                end
                for _, side in ipairs({"player", "enemy"}) do
                    local mon, value = battle[side], prepared[side]
                    mon.hp, mon.status, mon.statusTurns, mon.sleepDuration = value.hp, value.status, value.statusTurns, value.sleepDuration
                    for key, amount in pairs(value.pp) do mon.pp[key] = amount end
                end
            else
                HarnessFixtures.reset(game, options)
            end
            complete = true
        elseif command.op == "observe" then
            command.observation = HarnessDiagnostics.observe(game, command.args[1])
            complete = true
        elseif command.op == "quiesce" then
            assert(index == #commands and not Autopilot.isRecording(), "quiesce must be the final settled command")
            complete = true
        elseif command.op == "snapshot" or command.op == "shot" then complete = true
        elseif command.op == "catalog" then
            assert(VisualCatalog, "visual catalog unavailable")
            Autopilot.catalog = VisualCatalog.write(config.output_dir, command.parts[2])
            complete = true
        elseif command.op == "contracts" then
            assert(Contracts, "contracts unavailable")
            command.contracts = Contracts.run(command.parts[2])
            if command.contracts.ok then
                complete = true
            else
                -- Assign the text. assert() would clip the failure tail
                -- before result.json is published.
                failure = "runtime contracts failed: " .. Contracts.failures(command.contracts)
                complete = true
            end
        else
            complete = Autopilot.step(command.parts, game)
        end
    end)
    if not ok then failure = tostring(problem); complete = true end
    local finished = commands and commands[index]
    if finished and finished.contracts then
        -- The suite dropped the title score to fit. The frame that publishes
        -- the reply would file.run it into a fragmented pool and the result
        -- would never be written. Leave a missing score unloaded.
        keepMissingScores()
        -- Publish before the rest of this frame. The failure capture and the
        -- trace snapshot run after beforeFrame and can stall until timeout.
        if failure and request then
            publish("result.json", {
                id = request.id, status = "error", error = failure, snapshot = {},
                results = {{ command = index, op = finished.op, tick = tick, status = "error",
                    outcome = "ok", messages = {}, contracts = finished.contracts }},
            })
            contractResultPublished = true
            playdate.update = function() end
            request, commands, complete, failure = nil, nil, false, nil
            entries = {}
        end
    end
end

function Harness.afterFrame(game, runtimeError)
    HarnessCapture.tick, HarnessCapture.phase = tick, runtimeError and "partial-error" or "completed"
    if contractResultPublished then
        playdate.update = function() end
        return
    end
    if runtimeError then
        -- Preserve the first game failure. A partially completed transition
        -- must not execute again and overwrite it with secondary errors.
        playdate.update = function() end
        local command = commands and commands[index]
        if request and complete and command and command.contracts then
            -- The suite already returned its report. A later compressed read
            -- must not replace that report with an empty runtime error.
            spillEntry({
                command = index, op = command.op, tick = tick, status = "error",
                outcome = "ok", messages = {}, contracts = command.contracts,
            })
            entries = loadSpilledEntries()
            local published = pcall(function()
                publish("result.json", {
                    id = request.id, status = "error", error = failure or runtimeError,
                    results = entries, snapshot = {},
                })
            end)
            if published then
                request, commands, complete, failure = nil, nil, false, nil
                entries = {}
                return
            end
            entries[#entries] = nil
        end
        publish("runtime-error.json", { error = runtimeError, snapshot = HarnessDiagnostics.snapshot(game) })
        if request then finish(game, "error", runtimeError) end
        return
    end
    Autopilot.afterFrame()
    local terminal = request and complete and commands[index] and commands[index].op == "quiesce"
    if not config.journey_profile or terminal then
        HarnessCapture.recent()
    end
    watchMachines(game)
    if tick % 15 == 0 then
        publish("heartbeat.json", { status = "alive", active_id = request and request.id, command = index })
    end
    -- A journey trace samples tick 1 and every 60 frames. Completion does not
    -- force another row: press finishes in one frame and wait finishes on its
    -- last frame, and that was building a full snapshot on frames the host
    -- does not read. Those periodic rows keep the fields the trace readers
    -- use. The driver reads result.json after the request. That final
    -- snapshot, plus await, assert, shot, observe, and a state request, still
    -- sample the full graph on the frame they complete. A request that
    -- contains one of those reads keeps every command result on that same
    -- fresh graph, because the host can read an earlier result in the batch.
    -- Other finished commands keep the settled player and zone. A recording
    -- with no current command still traces every frame, and that row stays a
    -- full graph. Transitions wait for the next trace row. The 13000 KiB
    -- guard still picks the full graph or the settled stub on each frame that
    -- records a full graph.
    local commandNow = request and commands and commands[index]
    local profile = config.journey_profile
    -- 60 frames is one periodic sample. Recording and non-profile traces stay
    -- on their own cadence below.
    local tracePeriod = 60
    local traceDue = not profile or tick == 1 or tick % tracePeriod == 0
        or (request ~= nil and commandNow == nil)
    local reported = commandNow ~= nil and complete == true
    local deepRead = false
    if commands then
        for _, queued in ipairs(commands) do
            local op = queued.op
            if op == "await" or op == "assert" or op == "snapshot" or op == "gamestate"
                or op == "state" or op == "pokemon" or op == "shot" or op == "observe" then
                deepRead = true
                break
            end
        end
    end
    local readerNeedsFull = reported and (deepRead or index == #commands)
    if not traceDue and not reported then
        return
    end
    -- A full party/session snapshot is the allocation a heavy city cannot
    -- pay for beside an open menu. The malloc then sits instead of raising,
    -- and the frame never returns. A finished command still records the
    -- settled player and zone, including a move that is not the last
    -- command. An empty table encodes as an array and that move loses its
    -- player. Frames inside a wait keep a stub once the heap is at least
    -- 13000 KiB.
    local function settledCommandSnapshot(worldGame)
        local player = worldGame.player
        local root = worldGame.machine
        local world = root:get("overworld")
        return {
            root = root:getCurrent(),
            overworld = world and world.sub and world.sub:getCurrent() or nil,
            zone = getCurrentZoneKey(),
            zone_id = currentZone and currentZone.stableID,
            player = player and {
                x = player.gridX, y = player.gridY,
                facing = player.facing, moving = player.isMoving,
                settled = not player.isMoving,
                pendingEdgeDoor = player.pendingEdgeDoor ~= nil,
            } or { present = false },
            performance = { heap_kib = collectgarbage("count") },
        }
    end
    -- Periodic journey rows are the sample nobody awaits. Keep the fields
    -- profile_motion and the midgame trace walk actually read, and do not
    -- build the diagnostics graph for them.
    local function slimTraceSnapshot(worldGame)
        local player = worldGame.player
        local root = worldGame.machine
        local world = root:get("overworld")
        local sub = world and world.sub
        local exploring = root:getCurrent() == "overworld" and root:depth() == 1
            and sub and sub:getCurrent() == "explore"
        local actors = {}
        local manager = worldGame.npcManager
        local motion = manager and manager.motion
        local npcs = manager and manager.npcs
        if motion and motion.actor and npcs then
            for _, npc in ipairs(npcs) do
                local value = motion:actor(npc)
                if type(value) == "table" then
                    actors[#actors + 1] = { phase = value.phase }
                end
            end
        end
        return {
            root = root:getCurrent(),
            zone_id = currentZone and currentZone.stableID,
            player = player and {
                x = player.gridX, y = player.gridY,
                settled = not player.isMoving,
            } or { present = false },
            performance = { heap_kib = collectgarbage("count") },
            world_motion = {
                paused = not exploring,
                live = { actors = actors },
            },
        }
    end
    local heapNow = collectgarbage("count")
    local recordingTail = request ~= nil and commandNow == nil
    local slimPeriodic = profile and traceDue and not recordingTail
    local snapshot = {}
    local function takeDiagnostics()
        local ok, value = pcall(HarnessDiagnostics.snapshot, game)
        if not ok then return {} end
        return value
    end
    local function takeSettled()
        local ok, value = pcall(settledCommandSnapshot, game)
        if not ok then return {} end
        return value
    end
    local traceSnapshot
    if slimPeriodic then
        -- The periodic row is a new table. A command that finishes on the
        -- same frame keeps its own graph, so a later rewrite cannot alias.
        if reported and readerNeedsFull and (tick == 1 or heapNow < 13000) then
            snapshot = takeDiagnostics()
        elseif reported then
            snapshot = takeSettled()
        end
        local ok, value = pcall(slimTraceSnapshot, game)
        traceSnapshot = ok and value or {}
    else
        local takeFull = traceDue or readerNeedsFull
        if takeFull and (tick == 1 or heapNow < 13000) then
            snapshot = takeDiagnostics()
        elseif reported then
            snapshot = takeSettled()
        end
        traceSnapshot = snapshot
    end
    if traceDue then
        local event = envelope({ active_id = request and request.id, command = request and index,
            input = Autopilot.inputSnapshot(), transitions = transitions, snapshot = traceSnapshot })
        transitions = {}
        if not traceFile then
            local opened, handle = pcall(playdate.file.open, "trace.jsonl", playdate.file.kFileAppend)
            if opened and handle then traceFile = handle end
        end
        if traceFile then
            local wrote = pcall(function()
                json.encodeToFile(traceFile, false, event)
                traceFile:write("\n")
            end)
            if not wrote then
                pcall(function() traceFile:close() end)
                traceFile = nil
            end
        end
    end
    if tick == 1 then publish("ready.json", { status = "ready", sdk_version = config.sdk_version, snapshot = snapshot }) end
    if not request then return end
    local command = commands[index]
    if command and complete then
        local messages = Autopilot.takeResults()
        local outcome = "ok"
        for _, message in ipairs(messages) do
            if message:match("^err ") then failure = message end
            if message:match("^blocked ") then outcome = "blocked" end
            if message:match("^interrupted ") then outcome = "interrupted" end
            if message:match("^edge%-door ") then outcome = "edge-door" end
        end
        if outcome ~= (command.expect or "ok") then failure = "unexpected outcome: " .. outcome end
        if command.op == "shot" then
            HarnessCapture.write(command.args[1])
        end
        if failure and command.contracts then
            -- The report is already scored. A failure capture and a second
            -- full snapshot are the allocations that stall the reply until
            -- the host times out, so the names never reach result.json.
            publish("result.json", {
                id = request.id, status = "error", error = failure, snapshot = {},
                results = {{ command = index, op = command.op, tick = tick, status = "error",
                    outcome = outcome, messages = messages, contracts = command.contracts }},
            })
            playdate.update = function() end
            request, commands, complete, failure = nil, nil, false, nil
            entries = {}
            return
        end
        entries[#entries + 1] = spillEntry({ command = index, op = command.op, tick = tick, status = failure and "error" or "ok",
            outcome = outcome, messages = messages, snapshot = snapshot, contracts = command.contracts, observation = command.observation })
        entries = { entries[#entries] }
        if failure then
            HarnessCapture.write("failure")
            finish(game, "error", failure); return
        end
        if command.op == "quiesce" then
            -- Everything for this completed frame is published before the
            -- terminal acknowledgement. Main never updates this session again.
            Autopilot.resetControls()
            publish("captures-final.json", HarnessCapture.manifest())
            publish("heartbeat.json", { status = "quiescent", active_id = request.id })
            Harness.isQuiescent = true
        end
        index = index + 1
        complete = false
    end
    if index > #commands and not Autopilot.isRecording() then finish(game, "ok") end
end
