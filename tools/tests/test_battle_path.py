"""Self-move anchors, hidden damage totals, text-box advance, and SHIFT party."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/battle_path_host.lua'


def lua_binary():
    return host_env.lua_binary()


class BattlePathTests(unittest.TestCase):
    def test_animation_damage_box_and_shift_party(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('battle-path-host ok', completed.stdout)


RESOLUTION_HOST = r"""
-- Observable battle resolution: send text, Gen V order, and dispatch seams.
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
    kButtonA = 1,
    buttonJustPressed = function() return false end,
    buttonIsPressed = function() return false end,
    datastore = { read = function() return nil end, write = function() return true end },
}

import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "domain/party"
import "domain/storage"
import "data/items"
import "domain/inventory"
import "domain/itemStorage"
import "domain/worldMotion"
import "domain/coinWallet"
import "domain/safariGame"
import "domain/fieldTravel"
import "domain/decimalInteger"
import "game/daycare"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/items"
import "battle/battle"

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end

local function drain(battle)
    local lines = {}
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 80 then error("script did not finish: " .. tostring(battle.message)) end
        lines[#lines + 1] = battle.message or ""
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
    return table.concat(lines, "\n")
end

local function own(mon, moves)
    mon.moves = moves
    mon.pp = {}
    for _, key in ipairs(moves) do mon.pp[key] = moveData[key].maxPP end
end

local function open(species, other, trainer)
    local player = Pokemon(species, 20)
    local enemy = Pokemon(other, 20)
    local battle = Battle(player, enemy, trainer)
    drain(battle)
    eq(battle:phase(), "command", "intro")
    return battle, player, enemy
end

local function indexOf(text, needle)
    local at = text:find(needle, 1, true)
    if not at then error("missing " .. needle .. " in:\n" .. text) end
    return at
end

local function before(text, first, second)
    if indexOf(text, first) >= indexOf(text, second) then
        error(first .. " did not precede " .. second .. " in:\n" .. text)
    end
end

-- Wild and trainer send pages.
do
    local battle = Battle(Pokemon("rattata", 5), Pokemon("pidgey", 5))
    local text = drain(battle)
    eq(text:find("Wild PIDGEY\nappeared!", 1, true) ~= nil, true, "wild page")
    eq(text:find("A wild PIDGEY appeared!", 1, true), nil, "old wild page")
    print("wild-text")
    print("Wild PIDGEY")
    print("appeared!")
end
do
    local battle = Battle(Pokemon("pidgey", 5), Pokemon("rattata", 5), "BLUE")
    local text = drain(battle)
    eq(text:find("RATTATA\nappeared!", 1, true) ~= nil, true, "trainer page")
    eq(text:find("sent out", 1, true), nil, "old trainer page")
    print("trainer-text")
    print("RATTATA")
    print("appeared!")
end

-- Integer priority beats speed. Fractional priority breaks speed ties
-- inside one bracket and does not cross brackets.
do
    local battle, player, enemy = open("rattata", "pidgey")
    player.spe, enemy.spe = 5, 400
    own(player, {"quickAttack"})
    own(enemy, {"tackle"})
    assert(battle:selectMove(1))
    local text = drain(battle)
    before(text, "RATTATA used QUICK ATTACK!", "PIDGEY used TACKLE!")
    print("priority-order")
end
do
    local battle, player, enemy = open("rattata", "pidgey")
    player.spe, enemy.spe = 5, 400
    own(player, {"splash"})
    own(enemy, {"splash"})
    Battle.registerSeam("order", "fraction", function(_, turn)
        if turn.side == "player" then return {fraction = 0.1} end
    end)
    assert(battle:selectMove(1))
    local text = drain(battle)
    Battle.clearSeam("order", "fraction")
    before(text, "RATTATA used SPLASH!", "PIDGEY used SPLASH!")
    print("fraction-order")
end
do
    local battle, player, enemy = open("rattata", "pidgey")
    player.spe, enemy.spe = 5, 400
    own(player, {"quickAttack"})
    own(enemy, {"tackle"})
    Battle.registerSeam("order", "fraction", function(_, turn)
        if turn.side == "enemy" then return {fraction = 0.5} end
    end)
    assert(battle:selectMove(1))
    local text = drain(battle)
    Battle.clearSeam("order", "fraction")
    before(text, "RATTATA used QUICK ATTACK!", "PIDGEY used TACKLE!")
    print("fraction-stays-in-bracket")
end
do
    local battle, player, enemy = open("rattata", "pidgey")
    player.spe, enemy.spe = 5, 400
    own(player, {"splash"})
    own(enemy, {"splash"})
    local function playerTenth()
        return function(_, turn)
            if turn.side == "player" then return {fraction = 0.1} end
        end
    end
    Battle.registerSeam("order", "tenth-a", playerTenth())
    Battle.registerSeam("order", "tenth-b", playerTenth())
    Battle.registerSeam("order", "tenth-c", playerTenth())
    Battle.registerSeam("order", "tenth-d", function(_, turn)
        if turn.side == "enemy" then return {fraction = 0.3} end
    end)
    assert(battle:selectMove(1))
    local text = drain(battle)
    Battle.clearSeam("order", "tenth-a")
    Battle.clearSeam("order", "tenth-b")
    Battle.clearSeam("order", "tenth-c")
    Battle.clearSeam("order", "tenth-d")
    before(text, "PIDGEY used SPLASH!", "RATTATA used SPLASH!")
    print("fraction-tenths-tie")
end

-- Protect, Solar Beam, Skull Bash, and Bide stay on the engine path.
do
    local seen = {}
    Battle.registerSeam("move", "probe", function(battleNow)
        seen[battleNow.currentMoveKey or ""] = true
        return false
    end)
    local function run(moves, needle)
        local battle, player, enemy = open("rattata", "pidgey")
        player.spe, enemy.spe = 400, 5
        own(player, moves)
        own(enemy, {"tackle"})
        assert(battle:selectMove(1))
        local text = drain(battle)
        eq(text:find(needle, 1, true) ~= nil, true, needle)
    end
    run({"protect"}, "RATTATA protected itself!")
    run({"bide"}, "RATTATA is storing energy!")
    run({"solarBeam"}, "RATTATA took in sunlight!")
    run({"skullBash"}, "RATTATA lowered its head!")
    Battle.clearSeam("move", "probe")
    eq(seen.protect, nil, "protect reached a seam")
    eq(seen.bide, nil, "bide reached a seam")
    eq(seen.solarBeam, nil, "solar beam reached a seam")
    eq(seen.skullBash, nil, "skull bash reached a seam")
    eq(seen.tackle, true, "ordinary move missed the seam")
    print("engine-dispatch")
end

-- A registered move seam handles a move the engine would otherwise resolve.
do
    local battle, player, enemy = open("rattata", "pidgey")
    own(player, {"splash"})
    own(enemy, {"tackle"})
    player.spe, enemy.spe = 400, 5
    Battle.registerSeam("move", "splash", function(battleNow)
        if battleNow.currentMoveKey ~= "splash" then return false end
        battleNow:say("SEAM SPLASH")
        return true
    end)
    assert(battle:selectMove(1))
    local text = drain(battle)
    Battle.clearSeam("move", "splash")
    eq(text:find("SEAM SPLASH", 1, true) ~= nil, true, "seam splash")
    eq(text:find("But nothing happened!", 1, true), nil, "engine splash")
    print("move-seam")
end

-- Item seams run only after the built-in medicine path declines.
do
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
    local player = Pokemon("rattata", 40)
    local enemy = Pokemon("pidgey", 5)
    assert(session:party():add(player))
    local battle = Battle(player, enemy, nil, {party = session:party(), session = session})
    drain(battle)
    own(player, {"tackle"})
    own(enemy, {"tackle"})
    local seen = false
    Battle.registerSeam("item", "probe", function()
        seen = true
        return true, false, "blocked"
    end)
    local ok = battle:useItem("potion", 1)
    eq(ok, false, "potion accepted")
    eq(seen, false, "medicine consulted an item seam")
    Battle.clearSeam("item", "probe")
    local ignored, reason = battle:useItem("repel", 1)
    eq(ignored, false, "repel accepted")
    eq(reason, "unsupported-item-use", "repel reason")
    player.hp = player.maxHP - 5
    local before = player.hp
    Battle.registerSeam("item", "repel", function(battleNow, id)
        if id ~= "repel" then return false end
        battleNow.player.hp = math.min(battleNow.player.maxHP, battleNow.player.hp + 5)
        return true, true, {kind = "repel"}
    end)
    local accepted = battle:useItem("repel", 1)
    eq(accepted, true, "repel seam")
    eq(player.hp, before + 5, "repel heal")
    local text = drain(battle)
    Battle.clearSeam("item", "repel")
    eq(text:find("RED used REPEL!", 1, true) ~= nil, true, "repel line")
    eq(text:find("PIDGEY used TACKLE!", 1, true) ~= nil, true, "enemy after item")
    print("item-seam")
end

print("batrule-host ok")
"""


class BattleResolutionTests(unittest.TestCase):
    """Send text, fractional priority, and the order, move, and item seams."""

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "resolution.lua"
        path.write_text(RESOLUTION_HOST)
        completed = subprocess.run(
            [lua_binary(), str(path), str(ROOT)],
            check=False, capture_output=True, text=True)
        directory.cleanup()
        cls.completed = completed
        cls.output = completed.stdout

    def test_host_completes(self):
        self.assertEqual(
            self.completed.returncode, 0,
            self.completed.stderr or self.completed.stdout)
        self.assertIn("batrule-host ok", self.output)

    def test_wild_send_is_two_lines(self):
        self.assertIn("wild-text\nWild PIDGEY\nappeared!", self.output)
        self.assertNotIn("A wild PIDGEY appeared!", self.output)

    def test_trainer_send_names_the_pokemon(self):
        self.assertIn("trainer-text\nRATTATA\nappeared!", self.output)
        self.assertNotIn("sent out", self.output)

    def test_higher_priority_moves_before_a_faster_tackle(self):
        self.assertIn("priority-order", self.output)

    def test_fractional_priority_moves_the_slower_pokemon_first(self):
        self.assertIn("fraction-order", self.output)

    def test_fractional_priority_stays_inside_its_bracket(self):
        self.assertIn("fraction-stays-in-bracket", self.output)

    def test_three_tenths_tie_one_three_tenths_then_speed_wins(self):
        self.assertIn("fraction-tenths-tie", self.output)

    def test_protect_solar_beam_skull_bash_and_bide_stay_in_the_engine(self):
        self.assertIn("engine-dispatch", self.output)

    def test_move_seam_handles_a_move_without_the_engine_text(self):
        self.assertIn("move-seam", self.output)

    def test_item_seam_heals_then_the_enemy_moves(self):
        self.assertIn("item-seam", self.output)


CRASH_HOST = r"""
-- Jump Kick and High Jump Kick crash on a failed hit.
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
    kButtonA = 1,
    buttonJustPressed = function() return false end,
    buttonIsPressed = function() return false end,
    datastore = { read = function() return nil end, write = function() return true end },
}

import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "domain/party"
import "domain/storage"
import "data/items"
import "domain/inventory"
import "domain/itemStorage"
import "domain/worldMotion"
import "domain/coinWallet"
import "domain/safariGame"
import "domain/fieldTravel"
import "domain/decimalInteger"
import "game/daycare"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/items"
import "battle/battle"

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end

local function drain(battle)
    local lines = {}
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 80 then error("script did not finish: " .. tostring(battle.message)) end
        lines[#lines + 1] = battle.message or ""
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
    return table.concat(lines, "\n")
end

local function own(mon, moves)
    mon.moves = moves
    mon.pp = {}
    for _, key in ipairs(moves) do mon.pp[key] = moveData[key].maxPP end
end

local function attrs(slot)
    return {natureId = 0, abilitySlot = slot or "first", heldItem = "none"}
end

local function battleOf(userSpecies, foeSpecies, userSlot, foeSlot)
    local user = Pokemon(userSpecies, 50, attrs(userSlot))
    local foe = Pokemon(foeSpecies, 50, attrs(foeSlot))
    local battle = Battle(user, foe)
    drain(battle)
    user.spe, foe.spe = 400, 5
    return battle, user, foe
end

local function use(battle, user, foe, move, foeMove, seed, index)
    own(user, {move})
    own(foe, {foeMove})
    RulesRNG.seed(seed)
    assert(battle:selectMove(index or 1))
    return drain(battle)
end

-- Seed 2 misses both kicks after the foe's one-move choice roll.
-- Level 50 Hitmonlee has 110 max HP, so crash damage is 55.
do
    for _, move in ipairs({"jumpKick", "highJumpKick"}) do
        local battle, user, foe = battleOf("hitmonlee", "chansey")
        eq(user.maxHP, 110, move .. " max HP")
        local text = use(battle, user, foe, move, "splash", 2)
        eq(text:find("attack missed!", 1, true) ~= nil, true, move .. " missed")
        eq(text:find("kept going and crashed!", 1, true) ~= nil, true, move .. " crash line")
        eq(user.hp, user.maxHP - user.maxHP // 2, move .. " crash HP")
    end
    print("crash-miss")
end

-- Protect and Ghost immunity fail the move before accuracy.
do
    for _, move in ipairs({"jumpKick", "highJumpKick"}) do
        local battle, user, foe = battleOf("hitmonlee", "chansey")
        local text = use(battle, user, foe, move, "protect", 2)
        eq(text:find("CHANSEY protected itself!", 1, true) ~= nil, true, move .. " protect")
        eq(text:find("kept going and crashed!", 1, true) ~= nil, true, move .. " protect crash")
        eq(user.hp, 55, move .. " protect HP")
        battle, user, foe = battleOf("hitmonlee", move == "jumpKick" and "gastly" or "gengar")
        text = use(battle, user, foe, move, "splash", 2)
        eq(text:find("It doesn't affect", 1, true) ~= nil, true, move .. " immune")
        eq(text:find("kept going and crashed!", 1, true) ~= nil, true, move .. " immune crash")
        eq(user.hp, 55, move .. " immune HP")
    end
    print("crash-blocked")
end

-- A hit does not crash. Magic Guard blocks the recoil cause.
do
    local battle, user, foe = battleOf("hitmonlee", "chansey")
    local text = use(battle, user, foe, "jumpKick", "splash", 1)
    eq(text:find("attack missed!", 1, true), nil, "seed 1 hit")
    eq(text:find("kept going and crashed!", 1, true), nil, "hit crash line")
    eq(user.hp, 110, "hit user HP")
    battle, user, foe = battleOf("clefable", "chansey", "second")
    eq(user:ability(), 98, "magic guard")
    text = use(battle, user, foe, "jumpKick", "splash", 2)
    eq(text:find("attack missed!", 1, true) ~= nil, true, "magic guard missed")
    eq(text:find("kept going and crashed!", 1, true), nil, "magic guard crash line")
    eq(user.hp, user.maxHP, "magic guard HP")
    print("crash-exceptions")
end

-- Crash damage can faint the user.
do
    local battle, user, foe = battleOf("hitmonlee", "chansey")
    user.hp = 1
    local text = use(battle, user, foe, "jumpKick", "splash", 2)
    eq(text:find("kept going and crashed!", 1, true) ~= nil, true, "faint crash line")
    eq(text:find("HITMONLEE fainted!", 1, true) ~= nil, true, "faint line")
    eq(user.hp, 0, "faint HP")
    print("crash-faint")
end

-- An underground foe is the invulnerability miss, not an accuracy miss.
do
    local battle, user, foe = battleOf("hitmonlee", "sandshrew")
    -- Dig still releases after the miss. Keep that hit at the 1 HP minimum
    -- so the crash remainder stays visible.
    foe.atk, user.def = 1, 10000
    own(user, {"splash", "jumpKick"})
    own(foe, {"dig"})
    RulesRNG.seed(2)
    assert(battle:selectMove(1))
    local first = drain(battle)
    eq(first:find("burrowed its way underground!", 1, true) ~= nil, true, "dig charge")
    eq(battle:phase(), "command", "after dig")
    assert(battle:selectMove(2))
    local second = drain(battle)
    eq(second:find("attack missed!", 1, true) ~= nil, true, "underground miss")
    eq(second:find("kept going and crashed!", 1, true) ~= nil, true, "underground crash")
    eq(user.hp, 54, "underground HP")
    print("crash-underground")
end

print("crash-host ok")
"""


class JumpKickCrashTests(unittest.TestCase):
    """Jump Kick and High Jump Kick crash for half max HP on a failed hit."""

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "crash.lua"
        path.write_text(CRASH_HOST)
        completed = subprocess.run(
            [lua_binary(), str(path), str(ROOT)],
            check=False, capture_output=True, text=True)
        directory.cleanup()
        cls.completed = completed
        cls.output = completed.stdout

    def test_host_completes(self):
        self.assertEqual(
            self.completed.returncode, 0,
            self.completed.stderr or self.completed.stdout)
        self.assertIn("crash-host ok", self.output)

    def test_miss_costs_half_max_hp_for_both_kicks(self):
        self.assertIn("crash-miss", self.output)

    def test_protect_and_ghost_immunity_crash(self):
        self.assertIn("crash-blocked", self.output)

    def test_magic_guard_loses_none_and_a_hit_does_not_crash(self):
        self.assertIn("crash-exceptions", self.output)

    def test_crash_can_faint_the_user(self):
        self.assertIn("crash-faint", self.output)

    def test_underground_miss_crashes(self):
        self.assertIn("crash-underground", self.output)


ABILITY_HOST = r"""
-- Gen V Tinted Lens, Filter, Adaptability, and Scrappy.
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
    kButtonA = 1,
    buttonJustPressed = function() return false end,
    buttonIsPressed = function() return false end,
    datastore = { read = function() return nil end, write = function() return true end },
}

import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "domain/party"
import "domain/storage"
import "data/items"
import "domain/inventory"
import "domain/itemStorage"
import "domain/worldMotion"
import "domain/coinWallet"
import "domain/safariGame"
import "domain/fieldTravel"
import "domain/decimalInteger"
import "game/daycare"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/items"
import "battle/battle"

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end

local function drain(battle)
    local lines = {}
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 80 then error("script did not finish: " .. tostring(battle.message)) end
        lines[#lines + 1] = battle.message or ""
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
    return table.concat(lines, "\n")
end

local function own(mon, moves)
    mon.moves = moves
    mon.pp = {}
    for _, key in ipairs(moves) do mon.pp[key] = moveData[key].maxPP end
end

local function attrs(slot)
    return {natureId = 0, abilitySlot = slot or "first", heldItem = "none"}
end

local function battleOf(userSpecies, foeSpecies, userSlot, foeSlot, level)
    local user = Pokemon(userSpecies, level or 50, attrs(userSlot))
    local foe = Pokemon(foeSpecies, level or 50, attrs(foeSlot))
    local battle = Battle(user, foe)
    drain(battle)
    user.spe, foe.spe = 400, 5
    return battle, user, foe
end

local function use(battle, user, foe, move, foeMove, seed)
    own(user, {move})
    own(foe, {foeMove})
    RulesRNG.seed(seed)
    assert(battle:selectMove(1))
    local before = foe.hp
    local text = drain(battle)
    return before - foe.hp, text
end

-- Seed 2, level 50: Signal Beam vs Charmander is 38. Tinted Lens doubles it.
do
    local battle, user, foe = battleOf("venomoth", "charmander")
    eq(user:ability(), 19, "venomoth first")
    local amount, text = use(battle, user, foe, "signalBeam", "splash", 2)
    eq(amount, 38, "signal beam baseline")
    eq(text:find("not very effective", 1, true) ~= nil, true, "signal beam nve")
    battle, user, foe = battleOf("venomoth", "charmander", "second")
    eq(user:ability(), 110, "tinted lens")
    amount, text = use(battle, user, foe, "signalBeam", "splash", 2)
    eq(amount, 76, "tinted lens damage")
    eq(text:find("not very effective", 1, true) ~= nil, true, "tinted lens nve")
    battle, user, foe = battleOf("venomoth", "snorlax")
    amount, text = use(battle, user, foe, "signalBeam", "splash", 2)
    eq(amount, 37, "neutral signal beam")
    eq(text:find("not very effective", 1, true), nil, "neutral signal text")
    battle, user, foe = battleOf("venomoth", "snorlax", "second")
    eq(user:ability(), 110, "tinted lens neutral slot")
    amount = use(battle, user, foe, "signalBeam", "splash", 2)
    eq(amount, 37, "tinted lens neutral")
    print("ability-tinted")
end

-- Level 49 Shadow Ball is 78. Filter takes 3072/4096, which is 58.
do
    local battle, user, foe = battleOf("gastly", "mr", "first", "first", 49)
    eq(foe:ability(), 43, "soundproof")
    local amount, text = use(battle, user, foe, "shadowBall", "splash", 2)
    eq(amount, 78, "shadow ball baseline")
    eq(text:find("super effective", 1, true) ~= nil, true, "shadow ball se")
    battle, user, foe = battleOf("gastly", "mr", "first", "second", 49)
    eq(foe:ability(), 111, "filter")
    amount, text = use(battle, user, foe, "shadowBall", "splash", 2)
    eq(amount, 58, "filter damage")
    eq(text:find("super effective", 1, true) ~= nil, true, "filter se")
    battle, user, foe = battleOf("eevee", "mr")
    amount, text = use(battle, user, foe, "tackle", "splash", 2)
    eq(amount, 25, "neutral tackle")
    eq(text:find("super effective", 1, true), nil, "neutral tackle text")
    battle, user, foe = battleOf("eevee", "mr", "first", "second")
    eq(foe:ability(), 111, "filter neutral slot")
    amount = use(battle, user, foe, "tackle", "splash", 2)
    eq(amount, 25, "filter neutral")
    print("ability-filter")
end

-- Same Tackle is 25 with STAB 1.5. Adaptability uses STAB 2, which is 34.
do
    local battle, user, foe = battleOf("eevee", "snorlax")
    eq(user:ability(), 50, "run away")
    local amount = use(battle, user, foe, "tackle", "splash", 2)
    eq(amount, 25, "stab baseline")
    battle, user, foe = battleOf("eevee", "snorlax", "second")
    eq(user:ability(), 91, "adaptability")
    amount = use(battle, user, foe, "tackle", "splash", 2)
    eq(amount, 34, "adaptability damage")
    print("ability-adaptability")
end

-- Scrappy's Normal and Fighting moves ignore Ghost and keep the other type.
do
    local battle, user, foe = battleOf("kangaskhan", "gastly")
    eq(user:ability(), 48, "early bird")
    local amount, text = use(battle, user, foe, "tackle", "splash", 2)
    eq(text:find("doesn't affect", 1, true) ~= nil, true, "normal immune")
    eq(amount, 0, "normal immune damage")
    battle, user, foe = battleOf("kangaskhan", "gastly", "second")
    eq(user:ability(), 113, "scrappy")
    amount, text = use(battle, user, foe, "tackle", "splash", 2)
    eq(text:find("doesn't affect", 1, true), nil, "scrappy normal")
    eq(text:find("not very effective", 1, true), nil, "scrappy normal neutral")
    eq(amount > 0, true, "scrappy normal damage")
    battle, user, foe = battleOf("kangaskhan", "gengar")
    amount, text = use(battle, user, foe, "karateChop", "splash", 2)
    eq(text:find("doesn't affect", 1, true) ~= nil, true, "fighting immune")
    eq(amount, 0, "fighting immune damage")
    battle, user, foe = battleOf("kangaskhan", "gengar", "second")
    amount, text = use(battle, user, foe, "karateChop", "splash", 2)
    eq(text:find("not very effective", 1, true) ~= nil, true, "scrappy fighting poison")
    eq(text:find("doesn't affect", 1, true), nil, "scrappy fighting hit")
    eq(amount > 0, true, "scrappy fighting damage")
    battle, user, foe = battleOf("kangaskhan", "gastly")
    own(user, {"odorSleuth", "tackle"})
    own(foe, {"splash"})
    RulesRNG.seed(2)
    assert(battle:selectMove(1))
    local identified = drain(battle)
    eq(identified:find("was identified!", 1, true) ~= nil, true, "identified")
    eq(battle:phase(), "command", "after identify")
    local before = foe.hp
    assert(battle:selectMove(2))
    local tackled = drain(battle)
    eq(tackled:find("doesn't affect", 1, true), nil, "identified tackle")
    eq(before - foe.hp, 84, "identified damage")
    print("ability-scrappy")
end

print("ability-host ok")
"""


class DamageAbilityTests(unittest.TestCase):
    """Tinted Lens, Filter, Adaptability, and Scrappy follow Gen V."""

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "abilities.lua"
        path.write_text(ABILITY_HOST)
        completed = subprocess.run(
            [lua_binary(), str(path), str(ROOT)],
            check=False, capture_output=True, text=True)
        directory.cleanup()
        cls.completed = completed
        cls.output = completed.stdout

    def test_host_completes(self):
        self.assertEqual(
            self.completed.returncode, 0,
            self.completed.stderr or self.completed.stdout)
        self.assertIn("ability-host ok", self.output)

    def test_tinted_lens_doubles_a_not_very_effective_hit(self):
        self.assertIn("ability-tinted", self.output)

    def test_filter_reduces_a_super_effective_hit(self):
        self.assertIn("ability-filter", self.output)

    def test_adaptability_uses_stab_two(self):
        self.assertIn("ability-adaptability", self.output)

    def test_scrappy_ignores_ghost_and_keeps_the_other_type(self):
        self.assertIn("ability-scrappy", self.output)


FOLLOWUP_HOST = r"""
-- Scrappy trainer scoring ignores who acted last. A Jump Kick with no
-- target does not crash.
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
    kButtonA = 1,
    buttonJustPressed = function() return false end,
    buttonIsPressed = function() return false end,
    datastore = { read = function() return nil end, write = function() return true end },
}

import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "domain/party"
import "domain/storage"
import "data/items"
import "domain/inventory"
import "domain/itemStorage"
import "domain/worldMotion"
import "domain/coinWallet"
import "domain/safariGame"
import "domain/fieldTravel"
import "domain/decimalInteger"
import "game/daycare"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/items"
import "battle/battle"

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end

local function drain(battle)
    local lines = {}
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 80 then error("script did not finish: " .. tostring(battle.message)) end
        lines[#lines + 1] = battle.message or ""
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
    return table.concat(lines, "\n")
end

local function own(mon, moves)
    mon.moves = moves
    mon.pp = {}
    for _, key in ipairs(moves) do mon.pp[key] = moveData[key].maxPP end
end

local function attrs(slot)
    return {natureId = 0, abilitySlot = slot or "first", heldItem = "none"}
end

local function battleOf(userSpecies, foeSpecies, userSlot, foeSlot, level)
    local user = Pokemon(userSpecies, level or 50, attrs(userSlot))
    local foe = Pokemon(foeSpecies, level or 50, attrs(foeSlot))
    local battle = Battle(user, foe)
    drain(battle)
    user.spe, foe.spe = 400, 5
    return battle, user, foe
end

local function choiceKeys(best)
    local keys = {}
    for _, choice in ipairs(best) do keys[#keys + 1] = choice.key end
    table.sort(keys)
    return table.concat(keys, ",")
end

local function bestKeys(battle, foe, side)
    battle.aiTurns = 0
    battle:setDirection(side)
    return choiceKeys(battle:trainerMoveChoices(battle:availableMoves(foe)))
end

-- The foe is already fainted when the queued Jump Kick resolves. Showdown
-- returns before MoveFail, so the user keeps every HP.
do
    local battle, user, foe = battleOf("hitmonlee", "chansey")
    own(user, {"jumpKick"})
    own(foe, {"splash"})
    foe.hp = 0
    local hp = user.hp
    battle:runScript(function()
        battle:resolveRound({{
            side = "player", actor = user, move = moveData.jumpKick, key = "jumpKick",
        }})
    end)
    local text = drain(battle)
    eq(text:find("But there was no target!", 1, true) ~= nil, true, "no target line")
    eq(text:find("kept going and crashed!", 1, true) ~= nil, false, "no crash line")
    eq(user.hp, hp, "no target hp")
    print("followup-no-target")
end

-- Scrappy Kangaskhan against Gastly. Tackle is the best choice whichever
-- side acted last. Early Bird still prefers Acid in both directions.
do
    local battle, user, foe = battleOf("gastly", "kangaskhan", "first", "second")
    eq(user:ability(), 26, "gastly")
    eq(foe:ability(), 113, "scrappy foe")
    own(foe, {"tackle", "acid"})
    local afterPlayer = bestKeys(battle, foe, "player")
    local afterEnemy = bestKeys(battle, foe, "enemy")
    if afterPlayer ~= afterEnemy then
        error("scrappy choices differ after player " .. afterPlayer .. " after enemy " .. afterEnemy)
    end
    eq(afterPlayer, "tackle", "scrappy best")
    battle, user, foe = battleOf("gastly", "kangaskhan")
    eq(foe:ability(), 48, "early bird foe")
    own(foe, {"tackle", "acid"})
    eq(bestKeys(battle, foe, "player"), "acid", "early bird after player")
    eq(bestKeys(battle, foe, "enemy"), "acid", "early bird after enemy")
    print("followup-scrappy")
end

print("followup-host ok")
"""


class FollowupBattleTests(unittest.TestCase):
    """Scrappy scoring ignores the last actor, and a missing target does not crash."""

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "followup.lua"
        path.write_text(FOLLOWUP_HOST)
        completed = subprocess.run(
            [lua_binary(), str(path), str(ROOT)],
            check=False, capture_output=True, text=True)
        directory.cleanup()
        cls.completed = completed
        cls.output = completed.stdout

    def test_host_completes(self):
        self.assertEqual(
            self.completed.returncode, 0,
            self.completed.stderr or self.completed.stdout)
        self.assertIn("followup-host ok", self.output)

    def test_missing_target_does_not_crash(self):
        self.assertIn("followup-no-target", self.output)

    def test_scrappy_foe_scores_gastly_the_same_either_way(self):
        self.assertIn("followup-scrappy", self.output)


# The first rival is the imported Oak's Lab actor, not an authored NPC id.
# offerPartyLearning is left uncalled: the prize dialog is not this contract.
RIVAL_HOST = r"""
local ROOT = assert(arg[1], "repo path required")
local SOURCE = ROOT .. "/Source/"
local LAB = "authored:oaks_lab:npc:2"
local LIVE = "pokered:OAKS_LAB:objects:1"
local COUNTER = {bulbasaur = "charmander", charmander = "squirtle", squirtle = "bulbasaur"}
local SUPER = {charmander = "waterGun", squirtle = "vineWhip", bulbasaur = "ember"}
local GATE = {root = "overworld", overworld = "explore", settled = true}
local failures = {}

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

playdate = {
    kButtonA = 1,
    buttonJustPressed = function() return false end,
    buttonIsPressed = function() return false end,
    getCrankChange = function() return 0 end,
    isCrankDocked = function() return true end,
    graphics = {sprite = {removeAll = function() end}},
    display = {setOffset = function() end},
    datastore = {read = function() return nil end, write = function() return true end},
    file = {kFileRead = 3},
}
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

local function flatten(err)
    return tostring(err):gsub("%s+", " ")
end
local function fail(line)
    failures[#failures + 1] = line
    print("FAIL " .. line)
end
local function ok(line)
    print("OK " .. line)
end
local function shown(value)
    if value == nil then return "nil" end
    return tostring(value)
end

import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "domain/party"
import "domain/storage"
import "data/items"
import "domain/inventory"
import "domain/itemStorage"
import "domain/worldMotion"
import "domain/coinWallet"
import "domain/safariGame"
import "domain/fieldTravel"
import "domain/decimalInteger"
import "game/daycare"
import "domain/gameSession"
import "domain/specimen"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "domain/sessionCodec"
import "domain/pickup"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/items"
import "battle/battle"
import "game/sourceEvents"
import "game/trainerEvents"
import "game/story"
import "game/fieldBattle"
import "game/battleState"

Class("BattleScene")
function BattleScene:init(battle)
    self.battle = battle
    self.presentationAttached = true
end
function BattleScene:exit() end

local function accept(value) return value end

local function newSession(starter, rivalName, stage, outcome)
    local session = GameSession.newSession({
        validateWorld = accept,
        resolveLocation = accept,
        itemDefinitions = ItemData.definitions,
    }, {
        world = {schema = 1, zones = {}, zone_count = 0},
        location = {zone_id = "pokered:OAKS_LAB", x = 5, y = 7, facing = "up"},
        seed = 1,
    })
    assert(session:activateRNG())
    if rivalName then
        local named, why = session:setRivalName(rivalName)
        assert(named, why)
    end
    local intro = {stage = stage or "rival_fight"}
    if intro.stage ~= "pre_oak" and intro.stage ~= "lab_greet" and intro.stage ~= "choose" then
        intro.starter = starter
        intro.rivalStarter = COUNTER[starter]
        if outcome ~= nil then intro.rivalOutcome = outcome end
        if intro.stage == "rival_fight" or intro.stage == "pre_rival" then intro.rivalOutcome = nil end
    end
    local ready, problem = session:setIntro(intro)
    assert(ready, problem)
    if starter and intro.stage ~= "choose" then
        local player, why = Specimen.createForSession(session, starter, 5, "starter")
        assert(player, why)
        local recruited, reason = session:recruit(player)
        assert(recruited, reason)
        assert(session:inventory():credit(3000))
    end
    return session
end

local function makeGame(session)
    local npc = {
        name = "BLUE",
        trainerID = LIVE,
        gridX = 5, gridY = 6, facing = "down",
        def = {source_event_id = LIVE, source_sprite = "SPRITE_BLUE"},
        markInteracted = function(self)
            session:setTrainerDefeated(self.trainerID, true)
        end,
    }
    local game = {
        session = session,
        player = {gridX = 5, gridY = 7, isMoving = false},
        camera = {x = 0, y = 0, reset = function() end},
        npcManager = {npcs = {npc}},
        machine = {
            change = function() end,
            getCurrent = function() return "overworld" end,
            push = function() end,
            get = function() return nil end,
            depth = function() return 1 end,
        },
        getPlayerPokemon = function() return session:party():active() end,
        offerPartyLearning = function() end,
    }
    game.trainers = TrainerEvents(game)
    currentZone = {stableID = "pokered:OAKS_LAB", width = 20, height = 20}
    return game, npc
end

local function identity(mon)
    local iv = mon:individuals().ivs
    return mon.species, mon.level, table.concat(mon.moves, ","),
        string.format("%d,%d,%d,%d,%d,%d", iv.hp, iv.atk, iv.def, iv.spa, iv.spd, iv.spe)
end

local function aiLabel(battle, starter)
    battle.aiTurns = 0
    local super = SUPER[starter]
    local best = battle:trainerMoveChoices({
        {key = super, move = moveData[super]},
        {key = "tackle", move = moveData.tackle},
    })
    local keys = {}
    for _, choice in ipairs(best) do keys[#keys + 1] = choice.key end
    table.sort(keys)
    local both = {super, "tackle"}
    table.sort(both)
    local joined = table.concat(keys, "+")
    if joined == table.concat(both, "+") then return "rival1" end
    return joined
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

local function fight(starter, rivalName, kind)
    local session = newSession(starter, rivalName, "rival_fight")
    local enemy, why = Specimen.createForSession(session, COUNTER[starter], 5, "trainer",
        Specimen.blueTrainerPolicy(LAB))
    if not enemy then return {error = "enemy " .. tostring(why)} end
    local beforeSpecies, beforeLevel, beforeMoves, beforeIvs = identity(enemy)
    local game, npc = makeGame(session)
    local state = BattleState(game)
    state.machine = {change = function() end}
    local entered, problem = pcall(function()
        state:enter(session:party():active(), enemy, npc)
    end)
    local result = {
        session = session, game = game, state = state, enemy = enemy,
        species = beforeSpecies, level = beforeLevel, moves = beforeMoves, ivs = beforeIvs,
        same = true, money = session:inventory():money(),
        saved = session:trainerDefeated(LAB), live = session:trainerDefeated(LIVE),
        stage = session:getIntro().stage,
    }
    if not entered then
        result.enterError = flatten(problem)
        return result
    end
    local battle = state.battle
    local scored, ai = pcall(aiLabel, battle, starter)
    result.class = battle.trainerClass
    result.sceneClass = state.scene and state.scene.trainerClass or nil
    result.trainerName = battle.trainerName
    result.ai = scored and ai or ("error " .. flatten(ai))
    if kind == "victory" then
        battle.enemy.hp = 0
    else
        for _, mon in ipairs(battle.party:members()) do mon.hp = 0 end
    end
    battle.outcome = kind
    battle.machine:change("ended", kind)
    local ended, endProblem = pcall(function() battle:emitEnd() end)
    local species, level, moves, ivs = identity(enemy)
    result.species, result.level, result.moves, result.ivs = species, level, moves, ivs
    result.same = species == beforeSpecies and level == beforeLevel and moves == beforeMoves and ivs == beforeIvs
    result.money = session:inventory():money()
    result.saved = session:trainerDefeated(LAB)
    result.live = session:trainerDefeated(LIVE)
    result.stage = session:getIntro().stage
    result.outcome = game.lastBattleOutcome
    local lead = session:party():active()
    result.playerHp = lead and lead.hp or 0
    result.playerMax = lead and lead.maxHP or 0
    if not ended then result.endError = flatten(endProblem) end
    return result
end

local function reportWin(starter, rivalName)
    local name = rivalName or "BLUE"
    local result = fight(starter, rivalName, "victory")
    if result.error then
        fail(string.format("WIN starter=%s name=%s %s", starter, name, result.error))
        return nil
    end
    if result.enterError then
        fail(string.format("WIN starter=%s name=%s enter=%s", starter, name, result.enterError))
        return nil
    end
    local outcome = result.outcome or {}
    local line = string.format(
        "WIN starter=%s rival=%s name=%s money=%d delta=%d payout=%s trainer=%s class=%s scene=%s ai=%s saved=%s live=%s stage=%s same=%s species=%s level=%s ivs=%s moves=%s",
        starter, COUNTER[starter], shown(result.trainerName), result.money, result.money - 3000,
        shown(outcome.payout), shown(outcome.trainer_id), shown(result.class), shown(result.sceneClass),
        shown(result.ai), tostring(result.saved), tostring(result.live), shown(result.stage),
        result.same and "yes" or "no", shown(result.species), shown(result.level), result.ivs, result.moves)
    if result.endError then line = line .. " end=" .. result.endError end
    local good = not result.endError and result.money == 3175 and outcome.payout == 175
        and outcome.trainer_id == LAB and result.class == "OPP_RIVAL1" and result.sceneClass == "OPP_RIVAL1"
        and result.ai == "rival1" and result.saved == true and result.live == false
        and result.stage == "goodbye" and result.same and result.trainerName == name
        and result.species == COUNTER[starter] and result.level == 5
        and result.ivs == "16,18,16,16,16,16"
    if good then ok(line) else fail(line) end
    return result
end

local function main()
    local anne = BattleState.trainerClassFor("pokered:SS_ANNE_2F:objects:2", {name = "BLUE"})
    local misty = BattleState.trainerClassFor(nil, {name = "MISTY"})
    local sourced = BattleState.trainerClassFor("pokered:CERULEAN_GYM:objects:1",
        {class_source = "OPP_BUG_CATCHER", name = "MISTY"})
    local pin = string.format("PIN anne=%s misty=%s source=%s", shown(anne), shown(misty), shown(sourced))
    if anne == "OPP_RIVAL2" and misty == nil and sourced == "OPP_BUG_CATCHER" then ok(pin) else fail(pin) end
    local direct = BattleState.trainerClassFor(LIVE, {id = LAB, name = "BLUE", initial_lab = true})
    local classLine = "CLASS live-with-intro=" .. shown(direct)
    if direct == "OPP_RIVAL1" then ok(classLine) else fail(classLine) end

    local charmander = reportWin("charmander")
    reportWin("squirtle")
    reportWin("bulbasaur")
    reportWin("charmander", "GARY")

    if charmander and charmander.session and charmander.stage == "goodbye" then
        local intro = charmander.session:getIntro()
        local advanced = charmander.session:setIntro({
            stage = "done", starter = intro.starter, rivalStarter = intro.rivalStarter,
            rivalOutcome = intro.rivalOutcome,
        })
        local loaded, reason = nil, "not-advanced"
        if advanced then loaded, reason = reload(charmander.session) end
        if loaded then
            local line = string.format("SAVE money=%d saved=%s live=%s",
                loaded:inventory():money(), tostring(loaded:trainerDefeated(LAB)),
                tostring(loaded:trainerDefeated(LIVE)))
            if loaded:inventory():money() == 3175 and loaded:trainerDefeated(LAB)
                and not loaded:trainerDefeated(LIVE) then ok(line) else fail(line) end
        else
            fail("SAVE " .. flatten(reason))
        end
    else
        fail("SAVE no-goodbye-session")
    end

    local lost = fight("squirtle", nil, "defeat")
    if lost.error or lost.enterError or lost.endError or not lost.outcome then
        fail("LOSS " .. shown(lost.error or lost.enterError or lost.endError or "no-outcome"))
    else
        local healed = lost.playerHp == lost.playerMax and lost.playerHp > 0
        local line = string.format(
            "LOSS money=%d delta=%d healed=%s saved=%s won=%s trainer=%s payout=%s live=%s",
            lost.money, lost.money - 3000, healed and "yes" or "no", tostring(lost.saved),
            tostring(lost.outcome.won), shown(lost.outcome.trainer_id), shown(lost.outcome.payout),
            tostring(lost.live))
        local good = lost.money == 3000 and healed and lost.saved == false and lost.live == false
            and lost.outcome.won == false and lost.outcome.payout == 0
            and lost.outcome.trainer_id == LAB
        if good then ok(line) else fail(line) end
    end

    local sight = newSession("squirtle", nil, "pre_rival")
    local sightGame = makeGame(sight)
    local before = sightGame.trainers:sightProfile(LIVE)
    assert(sight:setIntro({stage = "rival_fight", starter = "squirtle", rivalStarter = "bulbasaur"}))
    local duringLive = sightGame.trainers:sightProfile(LIVE)
    local duringLab, duringErr
    local duringOk, duringProblem = pcall(function()
        duringLab = sightGame.trainers:sightProfile(LAB)
    end)
    if not duringOk then duringErr = flatten(duringProblem) end
    local again = sightGame.trainers:sightProfile(LIVE)
    assert(sight:setIntro({
        stage = "goodbye", starter = "squirtle", rivalStarter = "bulbasaur", rivalOutcome = true,
    }))
    local afterLive = sightGame.trainers:sightProfile(LIVE)
    local afterLab, afterErr
    local afterOk, afterProblem = pcall(function()
        afterLab = sightGame.trainers:sightProfile(LAB)
    end)
    if not afterOk then afterErr = flatten(afterProblem) end
    local function kind(profile)
        if profile == nil then return "none" end
        if profile.initial_lab and profile.id == LAB then return "intro" end
        return "other"
    end
    local sightLine = string.format(
        "SIGHT before=%s during-live=%s during-lab=%s again=%s after-live=%s after-lab=%s crash-during=%s crash-after=%s",
        kind(before), kind(duringLive), kind(duringLab), kind(again), kind(afterLive), kind(afterLab),
        duringErr and "yes" or "no", afterErr and "yes" or "no")
    if duringErr then sightLine = sightLine .. " during-error=" .. duringErr end
    if afterErr then sightLine = sightLine .. " after-error=" .. afterErr end
    local sightGood = kind(before) == "none" and kind(duringLive) == "intro" and kind(duringLab) == "intro"
        and kind(again) == "intro" and kind(afterLive) == "none" and kind(afterLab) == "none"
        and not duringErr and not afterErr
    if sightGood then ok(sightLine) else fail(sightLine) end

    local function defId(session, stage, zone, outcome)
        if stage ~= "choose" then
            session = newSession("squirtle", nil, stage, outcome)
        else
            session = newSession(nil, nil, "choose")
        end
        local game = makeGame(session)
        currentZone = {stableID = zone, width = 20, height = 20}
        local record = game.trainers:definition(LIVE)
        return record and record.id or "nil"
    end
    local outside = string.format("OUTSIDE choose=%s done=%s other-zone=%s during=%s",
        defId(nil, "choose", "pokered:OAKS_LAB"),
        defId(nil, "done", "pokered:OAKS_LAB", true),
        defId(nil, "rival_fight", "pokered:ROUTE_1"),
        defId(nil, "rival_fight", "pokered:OAKS_LAB"))
    if outside == "OUTSIDE choose=nil done=nil other-zone=nil during=" .. LAB then ok(outside) else fail(outside) end

    local function oldFight(liveFlag)
        local session = newSession("squirtle", nil, "done", true)
        if liveFlag then assert(session:setTrainerDefeated(LIVE, true)) end
        local loaded, reason = reload(session)
        if not loaded then
            fail(string.format("OLD live=%s reload=%s", tostring(liveFlag), flatten(reason)))
            return
        end
        local active, why = loaded:activateRNG()
        if not active then
            fail(string.format("OLD live=%s rng=%s", tostring(liveFlag), tostring(why)))
            return
        end
        local enemy, enemyWhy = Specimen.createForSession(loaded, "bulbasaur", 5, "trainer",
            Specimen.blueTrainerPolicy(LAB))
        if not enemy then
            fail(string.format("OLD live=%s enemy=%s", tostring(liveFlag), tostring(enemyWhy)))
            return
        end
        local game, npc = makeGame(loaded)
        local state = BattleState(game)
        state.machine = {change = function() end}
        local entered, problem = pcall(function()
            state:enter(loaded:party():active(), enemy, npc)
        end)
        if not entered then
            fail(string.format("OLD live=%s enter=%s", tostring(liveFlag), flatten(problem)))
            return
        end
        state.battle.enemy.hp = 0
        state.battle.outcome = "victory"
        state.battle.machine:change("ended", "victory")
        local ended, endProblem = pcall(function() state.battle:emitEnd() end)
        local money = loaded:inventory():money()
        local line = string.format("OLD live=%s money=%d paid=%s saved=%s",
            tostring(liveFlag), money, money == 3000 and "no" or "yes",
            tostring(loaded:trainerDefeated(LAB)))
        if not ended then line = line .. " end=" .. flatten(endProblem) end
        if ended and money == 3000 and not loaded:trainerDefeated(LAB) then ok(line) else fail(line) end
    end
    oldFight(true)
    oldFight(false)

    local goodbye = newSession("squirtle", nil, "goodbye", true)
    local record, reason = SessionCodec.encode(goodbye, GATE)
    local refused = record == nil and type(reason) == "string"
        and reason:find("transient intro stage cannot be saved", 1, true) ~= nil
    local continued = goodbye:setIntro({
        stage = "done", starter = "squirtle", rivalStarter = "bulbasaur", rivalOutcome = true,
    })
    local goodbyeLine = string.format("GOODBYE save=%s money=%d continued=%s",
        refused and "refused" or shown(reason), goodbye:inventory():money(), tostring(continued))
    if refused and continued and goodbye:inventory():money() == 3000
        and not goodbye:trainerDefeated(LAB) then ok(goodbyeLine) else fail(goodbyeLine) end
end

local ran, problem = xpcall(main, function(err) return debug.traceback(tostring(err), 2) end)
if not ran then fail("host " .. flatten(problem)) end
if #failures > 0 then os.exit(1) end
print("rival-payout-host ok")
"""


class RivalPayoutTests(unittest.TestCase):
    """First Oak's Lab rival win pays 175 once under the authored identity."""

    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "rival_payout.lua"
        path.write_text(RIVAL_HOST)
        completed = subprocess.run(
            [lua_binary(), str(path), str(ROOT)],
            check=False, capture_output=True, text=True)
        directory.cleanup()
        cls.completed = completed
        cls.output = (completed.stdout or "") + "\n" + (completed.stderr or "")

    def test_host_completes(self):
        self.assertEqual(self.completed.returncode, 0, self.output)
        self.assertIn("rival-payout-host ok", self.output)

    def test_each_starter_win_pays_175_once(self):
        for line in (
            "OK WIN starter=charmander rival=squirtle name=BLUE money=3175",
            "OK WIN starter=squirtle rival=bulbasaur name=BLUE money=3175",
            "OK WIN starter=bulbasaur rival=charmander name=BLUE money=3175",
        ):
            self.assertIn(line, self.output)
        self.assertNotIn("money=3500", self.output)

    def test_loss_keeps_intro_rules_and_records_saved_identity(self):
        self.assertIn(
            "OK LOSS money=3000 delta=0 healed=yes saved=false won=false trainer=authored:oaks_lab:npc:2 payout=0 live=false",
            self.output)

    def test_default_and_custom_rival_names(self):
        self.assertIn("OK WIN starter=charmander rival=squirtle name=BLUE money=3175", self.output)
        self.assertIn("OK WIN starter=charmander rival=squirtle name=GARY money=3175", self.output)
        self.assertNotIn("invalid-intro-trainer-battle", self.output)

    def test_save_and_reload_does_not_pay_again(self):
        self.assertIn("OK SAVE money=3175 saved=true live=false", self.output)

    def test_old_unpaid_win_is_not_paid_on_load(self):
        self.assertIn("OK OLD live=true money=3000 paid=no saved=false", self.output)
        self.assertIn("OK OLD live=false money=3000 paid=no saved=false", self.output)
        self.assertIn("OK GOODBYE save=refused money=3000 continued=true", self.output)

    def test_sight_profile_is_only_live_during_the_fight(self):
        self.assertIn(
            "OK SIGHT before=none during-live=intro during-lab=intro again=intro after-live=none after-lab=none crash-during=no crash-after=no",
            self.output)

    def test_live_id_outside_the_intro_stays_unresolved(self):
        self.assertIn(
            "OK OUTSIDE choose=nil done=nil other-zone=nil during=authored:oaks_lab:npc:2",
            self.output)

    def test_trainer_class_is_opp_rival1_for_scene_and_ai(self):
        self.assertIn("OK CLASS live-with-intro=OPP_RIVAL1", self.output)
        self.assertIn("class=OPP_RIVAL1 scene=OPP_RIVAL1 ai=rival1", self.output)

    def test_blue_species_level_moves_and_ivs_stay(self):
        self.assertNotIn("same=no", self.output)
        self.assertIn("ivs=16,18,16,16,16,16", self.output)
        self.assertIn("species=squirtle level=5", self.output)
        self.assertIn("species=bulbasaur level=5", self.output)
        self.assertIn("species=charmander level=5", self.output)

    def test_other_trainer_class_pins_hold(self):
        self.assertIn("OK PIN anne=OPP_RIVAL2 misty=nil source=OPP_BUG_CATCHER", self.output)


if __name__ == '__main__':
    unittest.main()
