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


if __name__ == '__main__':
    unittest.main()
