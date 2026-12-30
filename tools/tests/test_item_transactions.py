"""Buy, sell, toss, PC storage, vitamins, candy, repel, escape, and the doll."""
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
import "domain/inventory"
import "domain/itemStorage"

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end
local function bag(money)
    local inventory = Inventory(ItemData.definitions)
    if money then assert(inventory:credit(money)) end
    return inventory
end

local vitamin = Pokemon("chansey", 100)
local beforeHP = vitamin.maxHP
local stock = bag()
assert(stock:add("hpUp", 3))
local ok, plan = Items.use(stock, "hpUp", vitamin)
eq(ok, true, "hp up")
eq(vitamin.evs.hp, 10, "hp ev")
eq(plan.evGained, 10, "hp gain")
eq(vitamin.maxHP, beforeHP + 2, "hp stat")
eq(stock:quantity("hpUp"), 2, "two vitamins left")
vitamin.evs.hp = 95
vitamin:recalcStats()
ok, plan = Items.use(stock, "hpUp", vitamin)
eq(ok, true, "uncapped vitamin")
eq(plan.evGained, 10, "ten past the old hundred")
eq(vitamin.evs.hp, 105, "not clamped at 100")
eq(stock:quantity("hpUp"), 1, "one vitamin left")
vitamin.evs.hp = 100
vitamin:recalcStats()
local capped = vitamin.maxHP
ok, plan = Items.use(stock, "hpUp", vitamin)
eq(ok, false, "capped vitamin")
eq(plan, "no-effect", "capped reason")
eq(vitamin.evs.hp, 100, "ev unchanged")
eq(vitamin.maxHP, capped, "stat unchanged")
eq(stock:quantity("hpUp"), 1, "capped vitamin kept")
vitamin.evs.hp, vitamin.evs.atk, vitamin.evs.def = 95, 255, 155
vitamin:recalcStats()
ok, plan = Items.use(stock, "hpUp", vitamin)
eq(ok, true, "partial vitamin")
eq(plan.evGained, 5, "room to 510")
eq(vitamin.evs.hp, 100, "filled the total")
eq(stock:quantity("hpUp"), 0, "partial consumed")

local candy = Pokemon("charmander", 5)
candy.hp = 0
stock = bag()
assert(stock:add("rareCandy", 4))
ok, plan = Items.use(stock, "rareCandy", candy)
eq(ok, true, "candy")
eq(candy.level, 6, "level 6")
eq(candy.hp, 0, "candy does not heal")
eq(candy.xp, candy:xpForLevel(6), "xp at 6")
eq(#plan.moveChoices, 0, "no move at 6")
for _ = 1, 2 do
    ok, plan = Items.use(stock, "rareCandy", candy)
    eq(ok, true, "middle candy")
    eq(#plan.moveChoices, 0, "no move before 9")
end
ok, plan = Items.use(stock, "rareCandy", candy)
eq(ok, true, "ember candy")
eq(candy.level, 9, "level 9")
eq(plan.moveChoices[1].move, "ember", "ember queued")
eq(stock:quantity("rareCandy"), 0, "candies used")
local done = Pokemon("chansey", 100)
assert(stock:add("rareCandy", 1))
local left = stock:quantity("rareCandy")
ok, plan = Items.use(stock, "rareCandy", done)
eq(ok, false, "level 100")
eq(plan, "no-effect", "candy reason")
eq(done.level, 100, "stays 100")
eq(stock:quantity("rareCandy"), left, "candy kept")

local field = {steps = 250, allowEscape = false}
stock = bag()
assert(stock:add("repel", 1))
assert(stock:add("maxRepel", 1))
ok, plan = Items.useField(stock, "repel", field)
eq(ok, true, "repel")
eq(field.steps, 100, "repel replaces")
eq(plan.replaced, 250, "old steps")
eq(stock:quantity("repel"), 0, "repel consumed")
ok, plan = Items.useField(stock, "escapeRope", field)
eq(ok, false, "escape indoors")
eq(plan, "not-usable-here", "escape reason")
field.allowEscape = true
assert(stock:add("escapeRope", 1))
ok, plan = Items.useField(stock, "escapeRope", field)
eq(ok, true, "escape")
eq(plan.kind, "escape", "escape receipt")
eq(stock:quantity("escapeRope"), 0, "rope consumed")
eq(field.steps, 100, "escape leaves repel")

stock = bag()
assert(stock:add("pokeDoll", 1))
ok, plan = Items.useBattle(stock, "pokeDoll", "trainer")
eq(ok, false, "doll on a trainer")
eq(plan, "not-usable-here", "doll reason")
eq(stock:quantity("pokeDoll"), 1, "doll kept")
ok, plan = Items.useBattle(stock, "pokeDoll", "wild")
eq(ok, true, "doll")
eq(plan.kind, "flee", "flee")
eq(stock:quantity("pokeDoll"), 0, "doll consumed")

stock = bag(1000)
ok, plan = Items.buy(stock, "viridianMartClerkText", "potion", 1)
eq(ok, false, "viridian potion")
eq(plan, "not-stocked", "not stocked")
stock = bag(2100)
ok, plan = Items.buy(stock, "celadonMart4FClerkText", "linkCable", 1)
eq(ok, true, "bought cable")
eq(stock:money(), 0, "spent 2100")
ok, plan = Items.sell(stock, "linkCable", 1)
eq(ok, true, "sell cable")
eq(plan.total, 1050, "sells for half")
eq(stock:money(), 1050, "credited")
eq(stock:quantity("linkCable"), 0, "cable gone")

stock = bag()
assert(stock:add("potion", 2))
assert(stock:add("townMap", 1))
ok, plan = stock:toss("townMap", 1)
eq(ok, false, "toss key")
eq(plan, "important-item", "important")
eq(stock:quantity("townMap"), 1, "map remains")
ok = stock:toss("potion", 2)
eq(ok, true, "toss potions")
eq(stock:quantity("potion"), 0, "potions tossed")
ok, plan = Items.planUse("nugget", vitamin)
eq(ok, nil, "nugget plan")
eq(plan, "unsupported-item-use", "nugget passive")
ok, plan = Items.planUse("guardSpec", vitamin)
eq(plan, "unsupported-item-use", "guard spec stays with battle")
ok, plan = Items.planUse("pokeBall", vitamin)
eq(plan, "unsupported-item-use", "ball stays with battle")
ok, plan = Items.planUse("townMap", vitamin)
eq(plan, "unsupported-item-use", "key item")

local defs = ItemData.definitions
local pc = ItemStorage(defs)
stock = bag()
assert(stock:add("potion", 2))
local moved = assert(ItemStorage.transact(defs, stock:toData(), pc:toData(), "deposit", 1, 1))
eq(moved.bag.slots[1].quantity, 1, "deposited one")
eq(moved.pc.slots[1].id, "potion", "stored potion")
eq(moved.pc.slots[1].quantity, 1, "stored one")
local back = assert(ItemStorage.transact(defs, moved.bag, moved.pc, "withdraw", 1, 1))
eq(back.bag.slots[1].quantity, 2, "withdrew")
eq(#back.pc.slots, 0, "pc empty after withdraw")
local tossed = assert(ItemStorage.transact(defs, moved.bag, moved.pc, "toss", 1, 1))
eq(tossed.bag.slots[1].quantity, 1, "toss leaves the bag row")
eq(#tossed.pc.slots, 0, "tossed the stored potion")
local keys = bag()
assert(keys:add("townMap", 1))
local stored = assert(ItemStorage.transact(defs, keys:toData(), pc:toData(), "deposit", 1, 1))
local refused, why = ItemStorage.transact(defs, stored.bag, stored.pc, "toss", 1, 1)
eq(refused, nil, "key toss")
eq(why, "important-item", "important storage")
eq(stored.pc.slots[1].id, "townMap", "key still stored")
local again = bag()
assert(again:add("townMap", 1))
local duplicate, duplicateWhy = ItemStorage.transact(defs, again:toData(), stored.pc, "deposit", 1, 1)
eq(duplicate, nil, "second map")
eq(duplicateWhy, "unique-key-item", "unique key")
local packed = {version = 1, slots = {}}
for i = 1, 50 do packed.slots[i] = {id = "potion", quantity = 99} end
local donor = bag()
assert(donor:add("antidote", 1))
local blocked, blockedWhy = ItemStorage.transact(defs, donor:toData(), packed, "deposit", 1, 1)
eq(blocked, nil, "full pc")
eq(blockedWhy, "pc-full", "pc full")
local stuffed = {version = 1, slots = {}, money = 0}
for i = 1, 20 do stuffed.slots[i] = {id = "potion", quantity = 99} end
local held = {version = 1, slots = {{id = "potion", quantity = 1}}}
local noRoom, roomWhy = ItemStorage.transact(defs, stuffed, held, "withdraw", 1, 1)
eq(noRoom, nil, "full bag")
eq(roomWhy, "bag-full", "bag full")
print("item-transactions ok")
'''


class ItemTransactionTests(unittest.TestCase):
    def test_buy_sell_toss_storage_and_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "host.lua"
            path.write_text(HOST)
            completed = subprocess.run(
                [host_env.lua_binary(), str(path), str(ROOT)],
                check=False, capture_output=True, text=True,
            )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn("item-transactions ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
