"""The bag balance still draws a system-font dollar sign.

pret/pokered af519899 charmap.asm puts the money sign at $f0. TitleIdle
already maps ¥ to tile 112, and the mart, trainer card, and prize text
use it. BagState:draw still prints "$" through gfx.drawText.
"""

import os
import re
import shutil
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def pokered():
    reference = os.environ.get("POKERED_REFERENCE_DIR")
    if not reference:
        raise RuntimeError("explicit pinned POKERED_REFERENCE_DIR required; no skipped checks")
    return Path(reference)


class BagYenTests(unittest.TestCase):
    def test_charmap_money_sign_is_f0(self):
        charmap = (pokered() / "constants/charmap.asm").read_text().splitlines()
        money = [line for line in charmap if "charmap \"¥\"" in line]
        self.assertEqual(money, ["\tcharmap \"¥\",         $f0"])
        idle = (ROOT / "Source/game/titleIdle.lua").read_text()
        self.assertIn('["¥"] = 0xf0 - 0x80', idle)

    def test_bag_balance_uses_the_yen_tile(self):
        bag = (ROOT / "Source/game/bagState.lua").read_text()
        draw = bag.split("function BagState:draw", 1)[1].split("function BagState:", 1)[0]
        self.assertNotIn('"$"', draw)
        self.assertIn('GbFont.drawMoneyRight("¥"', draw)
        note = (ROOT / "tools/notes/lane-e-bag-yen.patch").read_text()
        self.assertIn('GbFont.drawMoneyRight("¥"', note)
        self.assertNotIn("MallocPoolSize", note)


# Drives BagState and ShopState. FieldGearState.enter and TownMapState.enter
# are replaced after the real modules load: pure-host has no map renderer.
# FieldGearRequests.prepare accepts the four gear ids BagState already routes
# through fieldKeyActions. Poke Flute is the field effect that reaches the
# refusal, because it is not one of those actions and SnorlaxStory is absent.
# Rod ids never reach it. Mart keys follow tools/generate_items.py: the
# pokered label with its first letter lowercased, skipping Unused* clerks.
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
local just, held = {}, {}
local image = {
    getSize = function() return 40, 40 end,
    sample = function() return 0 end,
    draw = function() end,
    drawScaled = function() end,
}
playdate = {
    kButtonA = 1, kButtonB = 2, kButtonUp = 3, kButtonDown = 4,
    kButtonLeft = 5, kButtonRight = 6,
    kColorWhite = 0, kColorBlack = 1,
    buttonJustPressed = function(button) return just[button] == true end,
    buttonIsPressed = function(button) return held[button] == true end,
    getCrankChange = function() return 0 end,
    isCrankDocked = function() return true end,
    datastore = {read = function() return nil end, write = function() return true end},
    graphics = {
        kColorWhite = 0, kColorBlack = 1,
        font = {new = function() return {} end},
        image = {new = function() return image end},
        getFont = function() return {} end,
        setFont = function() end,
        getTextSizeForMaxWidth = function() return 80, 14 end,
        setDrawOffset = function() end,
        getDrawOffset = function() return 0, 0 end,
        clear = function() end,
        setColor = function() end,
        fillRect = function() end,
        drawRect = function() end,
        drawText = function() end,
        drawTextInRect = function() end,
        drawPixel = function() end,
        pushContext = function() end,
        popContext = function() end,
        sprite = {addDirtyRect = function() end},
    },
}
import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "data/items"
import "data/evolutionData"
import "domain/party"
import "domain/inventory"
import "domain/pokemonCodec"
import "domain/decimalInteger"
import "domain/fieldTravel"
import "domain/safariGame"
import "domain/coinWallet"
import "domain/worldMotion"
import "domain/storage"
import "domain/itemStorage"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/items"
import "game/daycare"
import "domain/gameSession"
import "domain/evolution"
import "domain/teaching"
import "ui/menu"
import "ui/dialog"
import "game/partyState"
import "game/bagState"
import "game/shopState"
import "game/townMapState"
import "game/fieldGearState"

function TownMapData.location(id)
    if id == "pallet_town" then
        return {id = "PALLET_TOWN", name = "PALLET TOWN", x = 5, y = 6}
    end
    return nil
end
function TownMapState:enter()
    self.active = true
    self.phase = "browse"
    self.session = self.game.session
end
FieldGearRequests = {
    prepare = function(_, _, id)
        if id == "bicycle" or id == "oldRod" or id == "goodRod" or id == "superRod" then
            return {id = id}
        end
        return nil, "unsupported-field-gear"
    end,
}
function FieldGearState:enter(_, _, id)
    self.active = true
    self.id = id
    self.phase = "cast"
end

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end
local function samePlace(location)
    return {zone_id = location.zone_id, x = location.x, y = location.y, facing = location.facing}
end
local function press(game, button)
    just = {[button] = true}
    held = {[button] = true}
    game.machine:handleInput()
    just, held = {}, {}
end
local function newGame()
    local session = GameSession.newSession({
        itemDefinitions = ItemData.definitions,
        validateWorld = function(world) return world end,
        resolveLocation = samePlace,
        resolvePlayerLocation = samePlace,
    }, {location = {zone_id = "reds_house_2f", x = 5, y = 3, facing = "up"}})
    local mon = Pokemon("charmander", 5)
    mon.hp = 1
    assert(session:recruit(mon), "recruit")
    local game = {session = session, machine = StateMachine(), mon = mon}
    function game:offerPartyProgression() return true end
    local sub = StateMachine()
    sub:register("explore", State("explore"))
    sub:change("explore")
    local world = State("overworld")
    world.sub = sub
    game.player = {isMoving = false, isJumping = false, stepJustFinished = false}
    currentZone = {stableID = "pallet_town"}
    game.machine:register("overworld", world)
    game.machine:register("party", PartyState(game))
    game.machine:register("bag", BagState(game))
    game.machine:register("shop", ShopState(game))
    game.machine:register("townMap", TownMapState(game))
    game.machine:register("fieldGear", FieldGearState(game))
    game.machine:change("overworld")
    return game
end
local function emit(kind, fields)
    local parts = {kind}
    for index = 1, #fields, 2 do
        parts[#parts + 1] = fields[index] .. "=" .. tostring(fields[index + 1])
    end
    print(table.concat(parts, "|"))
end
local function openBag(game, id, quantity)
    assert(game.session:inventory():add(id, quantity or 1), "add " .. id)
    game.machine:push("bag")
end
local function toss(game, id, quantity)
    openBag(game, id, quantity or 1)
    press(game, playdate.kButtonA)
    press(game, playdate.kButtonDown)
    press(game, playdate.kButtonA)
    local bag = game.machine:get("bag")
    if bag.phase == "toss" then
        press(game, playdate.kButtonDown)
        press(game, playdate.kButtonA)
    end
    emit("TOSS", {"id", id, "qty", game.session:inventory():quantity(id),
        "message", bag.message or "", "state", game.machine:getCurrent()})
end
local function use(game, id)
    openBag(game, id, 1)
    press(game, playdate.kButtonA)
    press(game, playdate.kButtonA)
    if id == "potion" then
        eq(game.machine:getCurrent(), "party", "potion opens the party")
        press(game, playdate.kButtonA)
    end
    local bag = game.machine:get("bag")
    local party = game.machine:get("party")
    local gear = game.machine:get("fieldGear")
    emit("USE", {"id", id, "effect", ItemData.definitions[id].effect,
        "state", game.machine:getCurrent(), "phase", bag.phase or "",
        "qty", game.session:inventory():quantity(id), "message", bag.message or "",
        "visit", party.visit or 0, "hp", game.mon.hp, "gear", gear.id or ""})
end

local function main()
    toss(newGame(), "potion", 2)
    toss(newGame(), "hm01", 1)
    toss(newGame(), "townMap", 1)
    local missing = newGame()
    openBag(missing, "potion", 1)
    press(missing, playdate.kButtonA)
    press(missing, playdate.kButtonDown)
    press(missing, playdate.kButtonA)
    eq(missing.machine:get("bag").phase, "toss", "potion asks before it leaves")
    assert(missing.session:inventory():consume("potion", 1))
    press(missing, playdate.kButtonDown)
    press(missing, playdate.kButtonA)
    emit("TOSS", {"id", "potion-gone", "qty", missing.session:inventory():quantity("potion"),
        "message", missing.machine:get("bag").message or "", "state", missing.machine:getCurrent()})

    for _, id in ipairs({"pokeBall", "nugget", "ppUp", "oaksParcel", "pokeFlute"}) do
        use(newGame(), id)
    end
    for _, id in ipairs({"tm01", "hm01", "fireStone", "townMap", "bicycle", "oldRod", "goodRod", "superRod"}) do
        use(newGame(), id)
    end
    use(newGame(), "potion")

    local shopGame = newGame()
    assert(shopGame.session:inventory():credit(500000))
    local labels = {}
    for id in pairs(ItemData.marts) do labels[#labels + 1] = id end
    table.sort(labels)
    eq(#labels, 14, "fourteen marts")
    for _, label in ipairs(labels) do
        shopGame.machine:push("shop", {martId = label})
        local item = ItemData.marts[label][1]
        local price = ItemData.definitions[item].price
        local beforeMoney = shopGame.session:inventory():money()
        local beforeQty = shopGame.session:inventory():quantity(item)
        press(shopGame, playdate.kButtonA)
        press(shopGame, playdate.kButtonA)
        press(shopGame, playdate.kButtonA)
        press(shopGame, playdate.kButtonA)
        emit("MART", {"id", label, "item", item, "price", price,
            "money", beforeMoney - shopGame.session:inventory():money(),
            "qty", shopGame.session:inventory():quantity(item) - beforeQty,
            "phase", shopGame.machine:get("shop").phase})
        shopGame.machine:pop()
    end
    print("bag-shop-host ok")
end
local ok, err = xpcall(main, debug.traceback)
if not ok then
    io.stderr:write(tostring(err), "\n")
    os.exit(1)
end
'''


def clerk_labels(text):
    used, unused = [], []
    for label, _stock in re.findall(r"^(\w+)::[^\n]*\n\s*script_mart\s+([^\n]+)", text, re.M):
        if label.startswith("Unused"):
            unused.append(label)
        else:
            used.append(label[0].lower() + label[1:])
    return used, unused


def mart_keys():
    text = (ROOT / "Source/data/items.lua").read_text()
    block = text.split("marts = {", 1)[1].split("excluded = {", 1)[0]
    return re.findall(r"^\s+([A-Za-z0-9]+)\s*=\s*\{", block, re.M)


def host_rows():
    if getattr(host_rows, "rows", None) is not None:
        return host_rows.rows
    import subprocess
    import tempfile
    from tools.tests import _env as host_env
    directory = Path(tempfile.mkdtemp(prefix="m1-bag-host-"))
    path = directory / "host.lua"
    path.write_text(HOST)
    completed = subprocess.run(
        [host_env.lua_binary(), str(path), str(ROOT)],
        cwd=ROOT, check=False, text=True, capture_output=True)
    shutil.rmtree(directory, ignore_errors=True)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr or completed.stdout)
    rows = {}
    for line in completed.stdout.splitlines():
        if "|" not in line:
            continue
        kind, *pairs = line.split("|")
        fields = {}
        for pair in pairs:
            key, value = pair.split("=", 1)
            fields[key] = value
        rows.setdefault(kind, []).append(fields)
    if "bag-shop-host ok" not in completed.stdout:
        raise AssertionError(completed.stdout)
    host_rows.rows = rows
    return rows


class BagTransactionTests(unittest.TestCase):
    def test_toss_drops_a_potion_and_refuses_an_hm_and_a_key_item(self):
        rows = {row["id"]: row for row in host_rows()["TOSS"]}
        potion = rows["potion"]
        self.assertEqual(potion["qty"], "1")
        self.assertEqual(potion["message"], "Threw away one POTION.")
        self.assertEqual(potion["state"], "bag")
        for item_id in ("hm01", "townMap"):
            row = rows[item_id]
            self.assertEqual(row["qty"], "1", item_id)
            self.assertEqual(row["message"], "That's too important to toss.", item_id)
            self.assertEqual(row["state"], "bag", item_id)
        gone = rows["potion-gone"]
        self.assertEqual(gone["qty"], "0")
        self.assertEqual(gone["message"], "That item is no longer in your bag.")

    def test_field_use_refuses_bag_only_effects_and_keeps_party_and_gear(self):
        rows = {row["id"]: row for row in host_rows()["USE"]}
        refused = {
            "pokeBall": "ball",
            "nugget": "passive",
            "ppUp": "blocked",
            "oaksParcel": "elsewhere",
            "pokeFlute": "field",
        }
        for item_id, effect in refused.items():
            row = rows[item_id]
            self.assertEqual(row["effect"], effect, item_id)
            self.assertEqual(row["state"], "bag", item_id)
            self.assertEqual(row["message"], "That item can't be used here.", item_id)
            self.assertEqual(row["qty"], "1", item_id)
            self.assertEqual(row["visit"], "0", item_id)
        for item_id in ("tm01", "hm01"):
            row = rows[item_id]
            self.assertEqual(row["state"], "party", item_id)
            self.assertEqual(row["qty"], "1", item_id)
            self.assertEqual(row["visit"], "1", item_id)
        stone = rows["fireStone"]
        self.assertEqual(stone["state"], "party")
        self.assertEqual(stone["qty"], "1")
        self.assertEqual(stone["visit"], "1")
        potion = rows["potion"]
        self.assertEqual(potion["state"], "bag")
        self.assertEqual(potion["qty"], "0")
        self.assertEqual(potion["message"], "POTION was used on CHARMANDER.")
        self.assertGreater(int(potion["hp"]), 1)
        town = rows["townMap"]
        self.assertEqual(town["state"], "townMap")
        self.assertEqual(town["qty"], "1")
        self.assertEqual(town["message"], "")
        for item_id in ("bicycle", "oldRod", "goodRod", "superRod"):
            row = rows[item_id]
            self.assertEqual(row["state"], "fieldGear", item_id)
            self.assertEqual(row["phase"], "field-wait", item_id)
            self.assertEqual(row["gear"], item_id)
            self.assertEqual(row["qty"], "1", item_id)
            self.assertEqual(row["message"], "", item_id)

    def test_mart_clerk_labels_buy_at_the_mart_price(self):
        text = (ROOT / "tools/references/field-items/data/items/marts.asm").read_text()
        used, unused = clerk_labels(text)
        self.assertEqual(unused, ["UnusedBikeShopClerkText", "UnusedMartClerkText"])
        self.assertEqual(sorted(used), sorted(mart_keys()))
        self.assertEqual(len(used), 14)
        rows = host_rows()["MART"]
        self.assertEqual(sorted(row["id"] for row in rows), sorted(used))
        for row in rows:
            self.assertEqual(row["money"], row["price"], row["id"])
            self.assertEqual(row["qty"], "1", row["id"])
            self.assertNotEqual(row["price"], "0", row["id"])
            self.assertEqual(row["phase"], "result", row["id"])


if __name__ == "__main__":
    unittest.main()
