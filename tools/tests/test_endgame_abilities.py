"""Gen V effects for the endgame roster abilities that had no callback."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/endgame_ability_host.lua'
PROBE_DIR = Path(os.environ.get('TMPDIR') or (Path.home() / '.cache/pokemon-tmp'))

PREAMBLE = r'''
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
    datastore = { read = function() return nil end },
}
import "lib/oop"
import "lib/rng"
import "lib/statemachine"
import "data/individualData"
import "domain/individualStats"
import "data/pokemon"
import "domain/party"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/decimalInteger"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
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
        lines[#lines + 1] = battle.message
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
    return table.concat(lines, "\n")
end
local function script(battle, fn)
    battle:runScript(fn)
    return drain(battle)
end
local function own(mon, moves)
    mon.moves = moves
    mon.pp = {}
    for _, key in ipairs(moves) do
        mon.pp[key] = moveData[key].maxPP
    end
end
local function born(species, slot)
    return Pokemon(species, 50, {natureId = 0, abilitySlot = slot, heldItem = "none"})
end
local function open(player, enemy, ally)
    local party = Party()
    assert(party:add(player))
    if ally then assert(party:add(ally)) end
    local battle = Battle(player, enemy, nil, {party = party})
    drain(battle)
    eq(battle:phase(), "command", "intro")
    return battle
end
local function use(battle, side, key)
    battle:setDirection(side)
    return script(battle, function()
        battle:resolveTurn({
            side = side,
            actor = battle[side],
            key = key,
            move = moveData[key],
        })
    end)
end
local function attackOf(battle, mon, key, value)
    return battle.effects:attackStat(mon, moveData[key], value)
end
'''


def lua_binary():
    return host_env.lua_binary()


def assert_probe(test, body):
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        'w', suffix='.lua', prefix='m1-ability-', dir=PROBE_DIR, delete=False)
    path = Path(handle.name)
    try:
        handle.write(PREAMBLE)
        handle.write('\n')
        handle.write(body)
        handle.write('\nprint("m1-ability-probe ok")\n')
        handle.close()
        completed = subprocess.run(
            [lua_binary(), str(path), str(ROOT)],
            check=False, capture_output=True, text=True)
    finally:
        path.unlink(missing_ok=True)
    test.assertEqual(
        completed.returncode, 0, completed.stderr or completed.stdout)
    test.assertIn('m1-ability-probe ok', completed.stdout)


class EndgameAbilityTests(unittest.TestCase):
    def test_roster_abilities_do_their_gen5_effect_or_fail_out_loud(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(
            completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('endgame-ability-host ok', completed.stdout)

    def test_light_ball_follows_party_species_through_transform(self):
        assert_probe(self, r'''
local physical, special, status = "tackle", "thunderbolt", "growl"
local pikachu = born("pikachu", "first")
pikachu.heldItem = "lightBall"
local rattata = born("rattata", "first")
own(pikachu, {"transform"})
own(rattata, {"tackle"})
local battle = open(pikachu, rattata)
eq(attackOf(battle, pikachu, physical, 40), 80, "untransformed pikachu physical")
eq(attackOf(battle, pikachu, special, 40), 80, "untransformed pikachu special")
eq(attackOf(battle, pikachu, status, 40), 40, "light ball ignores status moves")
local text = use(battle, "player", "transform")
assert(text:find("transformed", 1, true), text)
eq(pikachu.species, "pikachu", "pikachu party species")
eq(battle.conditions:speciesOf(pikachu), "rattata", "pikachu current forme")
eq(attackOf(battle, pikachu, physical, 40), 80, "transformed pikachu physical")
eq(attackOf(battle, pikachu, special, 40), 80, "transformed pikachu special")

local ditto = born("ditto", "first")
ditto.heldItem = "lightBall"
local forme = born("pikachu", "first")
own(ditto, {"transform"})
own(forme, {"tackle"})
local dittoBattle = open(ditto, forme)
eq(attackOf(dittoBattle, ditto, physical, 40), 40, "untransformed ditto physical")
eq(attackOf(dittoBattle, ditto, special, 40), 40, "untransformed ditto special")
local dittoText = use(dittoBattle, "player", "transform")
assert(dittoText:find("transformed", 1, true), dittoText)
eq(ditto.species, "ditto", "ditto party species")
eq(dittoBattle.conditions:speciesOf(ditto), "pikachu", "ditto current forme")
eq(attackOf(dittoBattle, ditto, physical, 40), 40, "transformed ditto physical")
eq(attackOf(dittoBattle, ditto, special, 40), 40, "transformed ditto special")

local raichu = born("raichu", "first")
raichu.heldItem = "lightBall"
local raichuBattle = open(raichu, born("rattata", "first"))
eq(attackOf(raichuBattle, raichu, physical, 40), 40, "raichu physical")
eq(attackOf(raichuBattle, raichu, special, 40), 40, "raichu special")
local plain = born("pikachu", "first")
local plainBattle = open(plain, born("rattata", "first"))
eq(attackOf(plainBattle, plain, physical, 40), 40, "pikachu without light ball")
''')

    def test_thick_club_doubles_cubone_and_marowak_physical_attack(self):
        assert_probe(self, r'''
local function check(species)
    local mon = born(species, "first")
    mon.heldItem = "thickClub"
    local battle = open(mon, born("rattata", "first"))
    eq(attackOf(battle, mon, "tackle", 40), 80, species .. " physical")
    eq(attackOf(battle, mon, "thunderbolt", 40), 40, species .. " special")
end
check("cubone")
check("marowak")
local other = born("rattata", "first")
other.heldItem = "thickClub"
local battle = open(other, born("pidgey", "first"))
eq(attackOf(battle, other, "tackle", 40), 40, "thick club ignores rattata")
''')

    def test_volt_absorb_heals_and_stops_electric_moves(self):
        assert_probe(self, r'''
local jolteon = born("jolteon", "first")
eq(jolteon:ability(), 10, "jolteon volt absorb")
local pikachu = born("pikachu", "first")
own(pikachu, {"thunderbolt", "waterGun"})
local battle = open(pikachu, jolteon)
local full = jolteon.hp
local fullText = use(battle, "player", "thunderbolt")
eq(jolteon.hp, full, "full hp thunderbolt stays immune")
assert(fullText:find("Volt Absorb", 1, true), fullText)
jolteon.hp = 1
local heal = math.max(1, jolteon.maxHP // 4)
local hurtText = use(battle, "player", "thunderbolt")
eq(jolteon.hp, 1 + heal, "thunderbolt heals one quarter")
assert(hurtText:find("Volt Absorb", 1, true), hurtText)
local beforeWater = jolteon.hp
use(battle, "player", "waterGun")
assert(jolteon.hp < beforeWater, "water gun still damages " .. jolteon.hp)
eq(battle.effects:supported(10), true, "volt absorb supported")
''')

    def test_flame_body_burns_contact_attackers_except_fire(self):
        assert_probe(self, r'''
local function strikes(attackerSpecies, moveKey, seed)
    local attacker = born(attackerSpecies, "first")
    local magmar = born("magmar", "first")
    eq(magmar:ability(), 49, "magmar flame body")
    own(attacker, {moveKey})
    local battle = open(attacker, magmar)
    RulesRNG.seed(seed)
    use(battle, "player", moveKey)
    return attacker.status == "burn"
end
local burned, fireBurned, swiftBurned = 0, 0, 0
for seed = 1, 60 do
    if strikes("rattata", "tackle", seed) then burned = burned + 1 end
    if strikes("charmander", "tackle", seed) then fireBurned = fireBurned + 1 end
    if strikes("rattata", "swift", seed) then swiftBurned = swiftBurned + 1 end
end
if burned < 10 or burned > 26 then
    error("flame body contact burns expected about 18 of 60, got " .. burned)
end
eq(fireBurned, 0, "fire types burned")
eq(swiftBurned, 0, "non-contact burns")
local battle = open(born("rattata", "first"), born("magmar", "first"))
eq(battle.effects:supported(49), true, "flame body supported")
''')

    def test_hyper_cutter_blocks_opponent_attack_drops(self):
        assert_probe(self, r'''
local krabby = born("krabby", "first")
eq(krabby:ability(), 52, "krabby hyper cutter")
local foe = born("rattata", "first")
own(foe, {"growl", "tailWhip"})
own(krabby, {"superpower"})
local battle = open(krabby, foe)
local text = use(battle, "enemy", "growl")
eq(krabby.statStages.atk, 0, "growl attack")
assert(text:find("Hyper Cutter", 1, true), text)
use(battle, "enemy", "tailWhip")
eq(krabby.statStages.def, -1, "tail whip defense")
eq(krabby.statStages.atk, 0, "tail whip leaves attack")
use(battle, "player", "superpower")
eq(krabby.statStages.atk, -1, "self attack drop")
eq(battle.effects:supported(52), true, "hyper cutter supported")
''')

    def test_leaf_guard_blocks_status_and_yawn_in_sun(self):
        assert_probe(self, r'''
local function spore(seed, sun)
    local user = born("oddish", "first")
    local tangela = born("tangela", "second")
    eq(tangela:ability(), 102, "tangela leaf guard")
    own(user, {"stunSpore"})
    local battle = open(user, tangela)
    if sun then
        script(battle, function() battle.effects:setWeather("sunnyday") end)
    end
    RulesRNG.seed(seed)
    local text = use(battle, "player", "stunSpore")
    return tangela.status, text
end
local hitSeed
for seed = 1, 80 do
    local status = spore(seed, false)
    if status == "paralyze" then hitSeed = seed; break end
end
assert(hitSeed, "stun spore never landed")
local blocked, blockedText = spore(hitSeed, true)
eq(blocked, nil, "sun stun spore")
assert(blockedText:find("Leaf Guard", 1, true), blockedText)

local function yawn(sun)
    local user = born("slowpoke", "first")
    local tangela = born("tangela", "second")
    own(user, {"yawn"})
    local battle = open(user, tangela)
    if sun then
        script(battle, function() battle.effects:setWeather("sunnyday") end)
    end
    local text = use(battle, "player", "yawn")
    return battle.conditions:of(tangela).yawn, text, tangela.status
end
local pending, calmText, calmStatus = yawn(false)
assert(pending ~= nil, "yawn without sun")
eq(calmStatus, nil, "yawn is not immediate sleep")
assert(calmText:find("grew drowsy", 1, true), calmText)
local sunnyPending, sunnyText, sunnyStatus = yawn(true)
eq(sunnyPending, nil, "yawn in sun")
eq(sunnyStatus, nil, "yawn in sun status")
assert(sunnyText:find("Leaf Guard", 1, true), sunnyText)
local battle = open(born("tangela", "second"), born("oddish", "first"))
eq(battle.effects:supported(102), true, "leaf guard supported")
''')

    def test_magnet_pull_traps_steel_switch_and_flee(self):
        assert_probe(self, r'''
local function flee(playerSpecies, playerSlot, enemySpecies, enemySlot)
    local player = born(playerSpecies, playerSlot)
    local enemy = born(enemySpecies, enemySlot)
    local ally = born("pidgey", "first")
    local battle = open(player, enemy, ally)
    local ok, reason = battle:tryRun()
    return ok, reason, battle
end
local trapped, reason, battle = flee("magnemite", "second", "magnemite", "first")
eq(battle.player:ability(), 5, "steel magnemite is sturdy")
eq(battle.enemy:ability(), 42, "foe magnet pull")
eq(trapped, false, "steel flee")
eq(reason, "trapped", "steel flee reason")
eq(battle.effects:withdrawBlocked(battle.player), true, "steel withdrawBlocked")
local switched, why = battle:chooseParty(2)
eq(switched, false, "steel switch")
eq(why, "trapped", "steel switch reason")

local free, freeReason, freeBattle = flee("oddish", "first", "magnemite", "first")
eq(freeBattle.effects:withdrawBlocked(freeBattle.player), false, "grass withdrawBlocked")
eq(free, true, "normal flee " .. tostring(freeReason))
local plain, plainReason, plainBattle = flee("magnemite", "second", "pidgey", "first")
eq(plainBattle.effects:withdrawBlocked(plainBattle.player), false, "no magnet pull")
eq(plain, true, "steel without magnet pull " .. tostring(plainReason))

local grounded, groundReason, groundBattle = flee("oddish", "first", "diglett", "second")
eq(groundBattle.enemy:ability(), 71, "diglett arena trap")
eq(groundBattle.effects:withdrawBlocked(groundBattle.player), true, "arena trap blocks grounded")
eq(groundReason, "trapped", "arena trap still grounds")
eq(grounded, false, "arena trap flee")
local flying, flyingReason, flyingBattle = flee("pidgey", "first", "diglett", "second")
eq(flyingBattle.effects:withdrawBlocked(flyingBattle.player), false, "flying is not grounded")
eq(flying, true, "flying leaves arena trap " .. tostring(flyingReason))
local support = open(born("magnemite", "first"), born("rattata", "first"))
eq(support.effects:supported(42), true, "magnet pull supported")
''')

    def test_download_raises_the_weaker_defense_side_on_entry(self):
        assert_probe(self, r'''
local function entered(foeSpecies)
    local porygon = born("porygon", "second")
    eq(porygon:ability(), 88, "porygon download")
    local foe = born(foeSpecies, "first")
    local battle = open(porygon, foe)
    return battle, porygon, foe
end
local function expect(foeSpecies, stat)
    local battle, porygon, foe = entered(foeSpecies)
    local defense = foe.def
    local special = foe.spd
    if stat == "spa" then
        assert(defense >= special, foeSpecies .. " def " .. defense .. " spd " .. special)
        eq(porygon.statStages.spa, 1, foeSpecies .. " special attack")
        eq(porygon.statStages.atk, 0, foeSpecies .. " attack")
    else
        assert(special > defense, foeSpecies .. " def " .. defense .. " spd " .. special)
        eq(porygon.statStages.atk, 1, foeSpecies .. " attack")
        eq(porygon.statStages.spa, 0, foeSpecies .. " special attack")
    end
    eq(battle.effects:supported(88), true, "download supported")
    return battle, porygon
end
local capped, porygon = expect("rhydon", "spa")
expect("ditto", "spa")
expect("chansey", "atk")
local text = script(capped, function()
    porygon.statStages.spa = 6
    porygon.statStages.atk = 0
    capped.effects:entry(porygon)
end)
eq(porygon.statStages.spa, 6, "download special attack cap")
eq(porygon.statStages.atk, 0, "download cap leaves attack")
assert(text:find("won't go any higher", 1, true), text)
''')


if __name__ == '__main__':
    unittest.main()
