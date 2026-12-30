"""Balls, machines, rods, story keys, and blocked PP Up through their owners."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.tests import _env as host_env

ROOT = Path(__file__).resolve().parents[2]
HOST = r'''
local ROOT = assert(arg[1], "repo path required")
local SOURCE = ROOT .. "/Source/"
local loaded = {}
local function loadPlaydate(path)
    local handle = assert(io.open(path, "r"))
    local source = assert(handle:read("a"))
    handle:close()
    source = source:gsub("([%w_%.]+)%s*([%+%-])=%s*", "%1 = %1 %2 ")
    return assert(load(source, "@" .. path))
end
function import(name)
    if loaded[name] then return end
    loaded[name] = true
    local ok, problem = pcall(loadPlaydate, SOURCE .. name .. ".lua")
    if not ok then loaded[name] = nil; error(problem) end
    local chunk = problem
    ok, problem = pcall(chunk)
    if not ok then loaded[name] = nil; error(problem) end
end
playdate = {
    graphics = {
        kColorWhite = 0, kColorBlack = 1,
        font = {new = function() return {} end},
        image = {new = function() return {getSize=function() return 1,1 end} end},
        setFont = function() end, clear = function() end,
    },
}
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
        local raw = text:sub(start, i - 1)
        return math.tointeger(assert(tonumber(raw))) or tonumber(raw)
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
import "lib/oop"
import "lib/rng"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "battle/dsl"
import "battle/moves"
import "data/items"
import "domain/items"
import "domain/party"
import "domain/storage"
import "domain/inventory"
import "domain/itemStorage"
import "domain/worldMotion"
import "domain/coinWallet"
import "domain/hallOfFame"
import "domain/safariGame"
import "domain/fieldTravel"
import "domain/fieldCycling"
import "domain/fieldFishing"
import "domain/playTime"
import "game/daycare"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "domain/teaching"
import "data/captureData"
import "domain/capture"
import "data/machineData"
import "game/coastStory"
import "game/hiddenItems"
import "game/celadonServiceData"
import "game/celadonEconomy"
local serviceLoaded, serviceProblem = pcall(import, "game/kantoServices")

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end
local function session()
    local identity = function(value) return value end
    return GameSession({
        itemDefinitions = ItemData.definitions,
        validateWorld = identity,
        resolveLocation = identity,
    }, {location = {zone_id = "PALLET_TOWN", x = 1, y = 1, facing = "down"}, seed = 1})
end

local function rate(ball, mon)
    local params = assert(Capture.parameters({pokemon = mon, wild = true}, ball, 0))
    return params
end

local caterpie = Pokemon("caterpie", 5)
caterpie.hp = 1
local chansey = Pokemon("chansey", 50)
local balls = Inventory(ItemData.definitions)
assert(balls:add("masterBall", 1))
assert(balls:add("pokeBall", 2))
local master = assert(Capture.attempt({pokemon = caterpie, wild = true}, "masterBall", 0, RulesRNG.new(1)))
eq(master.caught, true, "master caught")
eq(master.guaranteed, true, "master guaranteed")
eq(master.guarantee, "master-ball", "master reason")
eq(balls:quantity("masterBall"), 1, "capture leaves the bag")
local ultra = rate("ultraBall", chansey)
local great = rate("greatBall", chansey)
local poke = rate("pokeBall", chansey)
eq(ultra.modifiedRate4096 > great.modifiedRate4096, true, "ultra beats great")
eq(great.modifiedRate4096 > poke.modifiedRate4096, true, "great beats poke")
eq(poke.guaranteed, false, "poke ball is not a guarantee")
eq(ultra.modifiedRate4096, 81920, "ultra rate")
eq(great.modifiedRate4096, 61440, "great rate")
eq(poke.modifiedRate4096, 40960, "poke rate")
local safari, safariWhy = Capture.parameters({pokemon = chansey, wild = true}, "safariBall", 0)
eq(safari, nil, "safari parameters")
eq(safariWhy, "unsupported-ball", "safari ball")
local used, why = Items.use(balls, "pokeBall", chansey)
eq(used, false, "bag ball")
eq(why, "unsupported-item-use", "bag ball reason")
eq(balls:quantity("pokeBall"), 2, "bag ball kept")

local game = session()
local mon = Pokemon("charmander", 5)
assert(game:party():add(mon))
eq(table.concat(mon.moves, ","), "scratch,growl", "starting moves")
assert(game:inventory():add("tm01", 1))
assert(game:inventory():add("hm01", 1))
assert(game:inventory():add("tm02", 1))
local request = assert(Teaching.prepare(game, mon, "tm01"))
local learned, result = Teaching.complete(request, "learn")
eq(learned, true, "tm01 learn")
eq(result.move, "megaPunch", "tm01 move")
eq(result.consumed, false, "tm01 reused")
eq(game:inventory():quantity("tm01"), 1, "tm01 remains")
eq(mon:hasMove("megaPunch"), true, "mega punch learned")
eq(mon.pp.megaPunch, 20, "mega punch pp")
request = assert(Teaching.prepare(game, mon, "hm01"))
learned, result = Teaching.complete(request, "learn")
eq(learned, true, "hm01 learn")
eq(result.move, "cut", "hm01 move")
eq(result.consumed, false, "hm01 reused")
eq(game:inventory():quantity("hm01"), 1, "hm01 remains")
eq(mon:hasMove("cut"), true, "cut learned")
local incompatible, incompatibleWhy = Teaching.prepare(game, mon, "tm02")
eq(incompatible, nil, "tm02")
eq(incompatibleWhy, "incompatible", "tm02 reason")
eq(game:inventory():quantity("tm02"), 1, "tm02 remains")
used, why = Items.use(game:inventory(), "tm01", mon)
eq(used, false, "medicine path ignores a tm")
eq(why, "unsupported-item-use", "tm medicine reason")
eq(game:inventory():quantity("tm01"), 1, "tm still stocked")

local old = FieldFishing.sample("oldRod", "PALLET_TOWN", RulesRNG.new(1))
eq(old.kind, "bite", "old rod")
eq(old.species, "magikarp", "old species")
eq(old.level, 5, "old level")
eq(old.draws, 0, "old draws")
local good = FieldFishing.sample("goodRod", "PALLET_TOWN", RulesRNG.new(1))
eq(good.kind, "bite", "good rod")
eq(good.species, "goldeen", "good species")
eq(good.level, 10, "good level")
eq(good.slot, 1, "good slot")
eq(good.draws, 2, "good draws")
local super = FieldFishing.sample("superRod", "PALLET_TOWN", RulesRNG.new(1))
eq(super.kind, "bite", "super rod")
eq(super.species, "tentacool", "super species")
eq(super.level, 15, "super level")
eq(super.slot, 1, "super slot")
eq(super.draws, 2, "super draws")
local empty = FieldFishing.sample("superRod", "ROUTE_1", RulesRNG.new(1))
eq(empty.kind, "no-fish", "route 1 has no super-rod table")
eq(empty.draws, 0, "no-fish draws")

local locked = CoastStory.gymDoor(18, 4, false)
eq(locked.text[1], "The door is", "locked line")
eq(locked.text[2], "locked...", "locked line 2")
eq(CoastStory.gymDoor(18, 4, true), nil, "key opens the gym")
eq(CoastStory.gymDoor(1, 1, false), nil, "other tile")
eq(HiddenItems.near(10, 10, 6, 10), true, "itemfinder inside")
eq(HiddenItems.near(10, 10, 5, 10), false, "itemfinder west edge")
eq(HiddenItems.near(10, 10, 15, 14), true, "itemfinder far corner")
eq(HiddenItems.near(10, 10, 15, 15), false, "itemfinder south edge")
eq(CoastStory.secretKey().item, "secretKey", "mansion key")

local story = session()
local holder = Pokemon("charmander", 5)
local bag = story:inventory()
assert(bag:add("townMap", 1))
assert(bag:add("oaksParcel", 1))
assert(bag:add("secretKey", 1))
assert(bag:add("ppUp", 1))
assert(bag:add("fireStone", 1))
local function kept(id)
    local ok, reason = Items.use(bag, id, holder)
    eq(ok, false, id)
    eq(reason, "unsupported-item-use", id .. " reason")
    eq(bag:quantity(id), 1, id .. " quantity")
end
kept("townMap")
kept("oaksParcel")
kept("secretKey")
kept("fireStone")
local scratch = holder.pp[holder.moves[1]]
kept("ppUp")
eq(holder.pp[holder.moves[1]], scratch, "pp up leaves pp")
eq(ItemData.definitions.ppUp.effect, "blocked", "pp up effect")
eq(ItemData.definitions.ppUp.blocked, "pp-boost-persistence", "pp up reason")
local record = assert(PokemonCodec.encode(holder))
local boostField = false
for key in pairs(record) do
    if key == "ppBoosts" then boostField = true end
end
eq(boostField, false, "codec has no pp boost field")

local refused, refusedWhy = CeladonEconomy.prepare(CeladonEconomy.observe(story), {kind = "coin-exchange"})
eq(refused, nil, "coin exchange without a case")
eq(refusedWhy, "no-coin-case", "coin case reason")
assert(bag:credit(1000))
assert(bag:add("coinCase", 1))
local planned = assert(CeladonEconomy.prepare(CeladonEconomy.observe(story), {kind = "coin-exchange"}))
eq(planned.kind, "coin-exchange", "coin plan")
eq(planned.coins, 50, "fifty coins")
eq(bag:money(), 1000, "plan does not spend")
eq(bag:quantity("coinCase"), 1, "case remains")

assert(type(KantoServices) == "table" and type(KantoServices.bicycleExchange) == "function", serviceProblem)
local shop = session()
assert(shop:inventory():add("bikeVoucher", 1))
local exchanged = KantoServices.bicycleExchange(shop)
eq(exchanged, true, "bicycle exchange")
eq(shop:inventory():quantity("bikeVoucher"), 0, "voucher handed off")
eq(shop:inventory():quantity("bicycle"), 1, "bicycle received")
print("item-reach ok")
'''


class ItemReachTests(unittest.TestCase):
    def test_balls_machines_rods_keys_and_blocked_pp_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "host.lua"
            path.write_text(HOST)
            completed = subprocess.run(
                [host_env.lua_binary(), str(path), str(ROOT)],
                check=False, capture_output=True, text=True,
            )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn("item-reach ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
