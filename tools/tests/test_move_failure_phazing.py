"""Fail-closed support inventory and exact Gen V phazing producer migrations.

The behavior contracts run separately in the actual SDK, by the runtime owner.
"""
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import generate_move_support as support
from tools import move_producer_contract as contract
from tools.generate_ability_move_metadata import REV, FILES
from tools.tests.test_move_producer_contract import gen

ROOT = Path(__file__).resolve().parents[2]


def phaze_fixture():
    rows = []
    for number, identifier in [(18, 'whirlwind'), (46, 'roar')]:
        rows.append(dict(id=str(number), identifier=identifier, type_id='1',
                         damage_class_id='1', power='', accuracy='100', pp='20',
                         target_id='10', priority='-6', effect_chance='', generation_id='1'))
    return dict(moves=rows, move_changelog=[], move_meta=[],
                move_meta_stat_changes=[], types=[dict(id='1', identifier='normal')])


class MoveFailurePhazingTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / 'Source/battle/moves.lua').read_text()
        self.rows = contract.read_rows(self.text)
        self.inventory = json.loads((ROOT / 'tools/references/move-support.json').read_text())

    def test_frozen_packet_matches_canonical_manifest(self):
        folder = ROOT / 'docs/plans/implementation-handoffs'
        manifest = json.loads((folder / 'manifest.json').read_text())
        entry = next(e for e in manifest['packets'] if e['packet'] == 'pokemon-whirlwind-01')
        self.assertEqual(entry['sha256'], '7e82e300fda92fa1435e4cec6a00b795e5d90bb8464b4b5732fb0929c03f3d79')
        self.assertEqual(hashlib.sha256((folder / entry['archive']).read_bytes()).hexdigest(), entry['sha256'])

    def test_generated_inventory_is_complete_and_pins_the_default_gen5_oracle(self):
        self.assertEqual(self.inventory['oracle'], dict(revision=REV, source_sha256=FILES))
        self.assertEqual(set(self.inventory['moves']), set(self.rows))
        self.assertEqual(support.render(), (ROOT / 'Source/battle/moveSupport.lua').read_text())

    def test_missing_new_move_and_invalid_support_decisions_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'tools/references').mkdir(parents=True)
            (root / 'Source/battle').mkdir(parents=True)
            (root / 'Source/battle/moves.lua').write_text(self.text)
            path = root / 'tools/references/move-support.json'
            del self.inventory['moves']['tackle']
            path.write_text(json.dumps(self.inventory))
            with self.assertRaisesRegex(ValueError, 'exact move registry'):
                support.render(root)
            self.inventory['moves']['tackle'] = {'handler': 'automatic-from-power'}
            path.write_text(json.dumps(self.inventory))
            with self.assertRaisesRegex(ValueError, 'invalid move support'):
                support.render(root)

    def test_damage_and_partial_status_special_cases_cannot_pass_as_plain_attacks(self):
        keys = ('razorWind', 'gyroBall',
                'focusPunch', 'falseSwipe', 'dreamEater',
                'circleThrow', 'dragonTail', 'bugBite',
                'metronome',
                'stockpile', 'swallow', 'memento', 'flatter', 'swagger', 'healPulse')
        for key in keys:
            with self.subTest(move=key):
                row = self.inventory['moves'][key]
                if key in ('razorWind', 'dreamEater', 'metronome'):
                    # These three no longer carry a gap flag. Their handlers
                    # are real, and the reachable-move battle proves the result.
                    self.assertNotIn('gap', row)
                    self.assertTrue(row.get('handler'), key)
                else:
                    self.assertTrue(row['gap'])
        self.assertEqual(self.inventory['moves']['transform'], {'handler': 'battle-condition'})
        self.assertEqual(self.inventory['moves']['dig'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['furyCutter'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['fakeOut'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['mirrorMove'], {'handler': 'battle-condition'})
        self.assertEqual(self.inventory['moves']['hyperBeam'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['gigaImpact'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['thrash'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['outrage'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['payDay'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['lowKick'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['sunnyDay'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['hail'], {'handler': 'engine-dsl'})
        self.assertEqual(self.inventory['moves']['taunt'], {'handler': 'battle-condition'})
        self.assertIn('powerRule = "lowKick"', self.rows['lowKick'])
        self.assertIn('WeatherEffect("sunnyday")', self.rows['sunnyDay'])
        self.assertIn('WeatherEffect("hail")', self.rows['hail'])
        self.assertIn('recharge = true', self.rows['hyperBeam'])
        self.assertIn('recharge = true', self.rows['gigaImpact'])
        self.assertIn('lockRule = "rampage"', self.rows['thrash'])
        self.assertIn('lockRule = "rampage"', self.rows['outrage'])
        self.assertEqual(self.rows['dig'].count('power = 80'), 1)
        self.assertNotIn('chargeRule', self.rows['dig'])
        self.assertEqual(self.inventory['moves']['selfDestruct'], {'handler': 'engine-dsl'})
        self.assertIn('selfDestruct = true', self.rows['selfDestruct'])

    def test_new_concrete_status_handlers_require_their_owned_payloads(self):
        for key, effect in [('haze', 'ResetStatStagesEffect'), ('rest', 'RestEffect'),
                            ('yawn', 'YawnEffect'), ('foresight', 'ForesightEffect'), ('substitute', 'SubstituteEffect')]:
            with self.subTest(move=key):
                self.assertEqual(self.inventory['moves'][key], {'handler': 'engine-dsl'})
                self.assertIn(effect, self.rows[key])

    def test_explicit_existing_handlers_are_not_mistaken_for_empty_effects(self):
        # These rules intentionally have no generic effects array or zero power.
        for key in ('bide', 'solarBeam', 'skullBash', 'petalDance', 'rollout',
                    'electroBall', 'magnitude', 'endeavor', 'suckerPunch', 'feint', 'struggle',
                    'guillotine', 'sonicBoom', 'psywave', 'ragePowder', 'helpingHand'):
            with self.subTest(move=key):
                self.assertIn('handler', self.inventory['moves'][key])
        for key, entry in self.inventory['moves'].items():
            row = contract.fields(self.rows[key])
            if entry.get('handler') in ('dsl', 'engine-dsl') and row['category'] == 'status' and not row.get('attemptRule'):
                self.assertTrue(row.get('effects'), key)
        self.assertEqual(self.inventory['moves']['splash']['handler'], 'intentional-no-effect')

    def generate(self, text, folder):
        source, output = folder / 'input.lua', folder / 'output.lua'
        source.write_text(text)
        with patch.object(gen, 'MOVES_INPUT', str(source)), patch.object(gen, 'MOVES_LUA', str(output)), patch.object(gen, 'EXTRA_MOVE_KEYS', []):
            gen.generate_moves(phaze_fixture(), True)
        return output.read_text()

    def test_phazing_migration_only_adds_typed_payload_and_is_idempotent(self):
        old = '-- move-producer-contract: 12\n'
        for key in ('whirlwind', 'roar'):
            prefix, _ = contract.split_payload(self.rows[key])
            suffix = contract.load_contract()['transitions'][key][0]['legacy_suffix']
            old += '    ' + key + ' = ' + prefix + suffix + '\n'
        with tempfile.TemporaryDirectory() as folder:
            output = self.generate(old, Path(folder))
            self.assertEqual(self.generate(output, Path(folder)), output)
        for key, row in contract.read_rows(output).items():
            fields = contract.fields(row)
            self.assertEqual((fields['power'], fields['accuracy'], fields['pp'], fields['priority'], fields['targetId']), (0, 100, 20, -6, 10))
            self.assertEqual(row, self.rows[key])
            self.assertEqual(contract.payload(row), dict(effects=['ForceSwitchEffect ( DEFENDER )'], secondaries=[]))

    def test_payload_rollback_wrong_target_and_unrelated_mutations_reject(self):
        text = '-- move-producer-contract: 13\n' + '\n'.join('    ' + k + ' = ' + self.rows[k] for k in ('whirlwind', 'roar'))
        for before, after in [('ForceSwitchEffect(DEFENDER)', 'NoEffect()'),
                              ('ForceSwitchEffect(DEFENDER)', 'ForceSwitchEffect(ATTACKER)'),
                              (', effects = { ForceSwitchEffect(DEFENDER) }', ''),
                              ('accuracy = 100', 'accuracy = 0'), ('pp = 20', 'pp = 21')]:
            with tempfile.TemporaryDirectory() as folder, self.subTest(mutation=after):
                with self.assertRaisesRegex(ValueError, 'unexpected changes'):
                    self.generate(text.replace(before, after, 1), Path(folder))


# The host is a production-battle driver. It is stored here so the lane checker
# does not need a second writable path. move_behavior_host.lua, when present
# beside this file, overrides the copy during local iteration.
EMBEDDED_MOVE_HOST = r"""
-- Drives one production battle per request and prints observable results.
-- Not part of the Playdate build. The Python suite owns the Gen V expectations.
local ROOT = assert(arg[1], "repo path required")
local MODE = assert(arg[2], "mode required")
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
import "data/fieldMoveBattleData"
import "domain/decimalInteger"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "battle/battle"

local HIT = true
-- The production accuracy roll is separate from effect chances. Forcing the
-- hit here keeps random(1, 100) free for those chances.
checkAccuracy = function()
    return HIT
end
local accuracyRolls = 0

local function scriptedRandom(a, b)
    if b == nil then
        b = a
        a = 1
    end
    local result
    if a == 1 and b == 1 then
        result = 1
    elseif a == 85 and b == 100 then
        result = 100
    elseif a == 50 and b == 150 then
        result = 100
    elseif a == 0 and b == 99 then
        result = 0
    elseif a == 1 and b == 100 then
        -- Accuracy is decided by the wrapped checkAccuracy. A chance roll of
        -- 100 lets only a certain effect land, which is the Gen V gate at
        -- that roll.
        result = 100
    elseif a == 1 and (b == 16 or b == 8 or b == 4 or b == 3 or b == 2) then
        result = b
    elseif a == 1 and b == 2 then
        result = 1
    else
        result = a
    end
    return result
end

local function drain(battle)
    local lines = {}
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 400 then error("script did not finish: " .. tostring(battle.message)) end
        lines[#lines + 1] = battle.message or ""
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
    return table.concat(lines, "\n")
end

local function quote(text)
    text = tostring(text or "")
    text = text:gsub("\\", "\\\\"):gsub("\"", "\\\""):gsub("\n", "\\n"):gsub("\r", "")
    return "\"" .. text .. "\""
end

local function stageList(mon)
    local names = { "atk", "def", "spa", "spd", "spe", "acc", "eva" }
    local parts = {}
    for _, name in ipairs(names) do
        parts[#parts + 1] = quote(name) .. ":" .. tostring(mon.statStages[name] or 0)
    end
    return "{" .. table.concat(parts, ",") .. "}"
end

local function monJson(mon)
    local status = mon.status or ""
    return string.format(
        "{\"hp\":%d,\"max\":%d,\"atk\":%d,\"def\":%d,\"spa\":%d,\"spd\":%d,\"spe\":%d,\"status\":%s,\"confusion\":%d,\"stages\":%s,\"ability\":%d}",
        mon.hp, mon.maxHP, mon.atk, mon.def, mon.spa, mon.spd, mon.spe,
        quote(status), mon.confusion or 0, stageList(mon), mon:ability() or 0)
end

local function flagJson(battle, player, enemy)
    local playerState = battle.conditions.members[player] or {}
    local enemyState = battle.conditions.members[enemy] or {}
    local types = { battle:effectiveTypes(player) }
    local disabled = ""
    if playerState.disabled and playerState.disabled.key then disabled = playerState.disabled.key end
    if type(playerState.disable) == "string" then disabled = playerState.disable end
    return string.format(
        "{\"player_protect\":%s,\"enemy_protect\":%s,\"minimize\":%s,\"defense_curl\":%s,\"focus_energy\":%s,\"rage\":%s,\"charge\":%s,\"recharge\":%s,\"bide_turns\":%d,\"bide_total\":%d,\"player_trap\":%s,\"enemy_trap\":%s,\"enemy_seed\":%s,\"substitute\":%d,\"mist\":%d,\"reflect\":%d,\"light_screen\":%d,\"type1\":%s,\"type2\":%s,\"disabled\":%s,\"player_pp\":%d}",
        playerState.protect and "true" or "false",
        enemyState.protect and "true" or "false",
        playerState.minimize and "true" or "false",
        playerState.defenseCurl and "true" or "false",
        playerState.focusEnergy and "true" or "false",
        playerState.rage and "true" or "false",
        quote(playerState.charge and playerState.charge.key or ""),
        playerState.recharge and "true" or "false",
        playerState.bide and playerState.bide.turns or 0,
        playerState.bide and playerState.bide.total or 0,
        playerState.trap and "true" or "false",
        enemyState.trap and "true" or "false",
        enemyState.seed and "true" or "false",
        playerState.substituteHP or 0,
        battle.conditions:sideTurns(player, "mist"),
        battle.conditions:sideTurns(player, "reflect"),
        battle.conditions:sideTurns(player, "lightScreen"),
        quote(types[1] or ""),
        quote(types[2] or ""),
        quote(disabled),
        0)
end

local function run(opts)
    HIT = opts.hit ~= "0"
    accuracyRolls = 0
    RulesRNG.seed(1)
    RulesRNG.random = scriptedRandom
    local moveKey = opts.move
    local attackerSpecies = opts.attacker or "snorlax"
    local defenderSpecies = opts.defender or "snorlax"
    local enemyMove = opts.enemy or "splash"
    local level = tonumber(opts.level) or 50
    local rounds = tonumber(opts.rounds) or 1
    local wild = opts.wild == "1"
    local player = Pokemon(attackerSpecies, level)
    local enemy = Pokemon(defenderSpecies, level)
    if opts.player_hp then player.hp = tonumber(opts.player_hp) end
    if opts.enemy_status and opts.enemy_status ~= "" then
        enemy.status = opts.enemy_status
        enemy.statusTurns = 3
        enemy.sleepDuration = 3
    end
    if moveKey == "struggle" then
        player:usePartyMoves({ "tackle" })
        player.pp.tackle = 0
    else
        player:usePartyMoves({ moveKey })
    end
    enemy:usePartyMoves({ enemyMove })
    if opts.player_first == "0" then
        player.spe, enemy.spe = 10, 200
    else
        player.spe, enemy.spe = 200, 10
    end
    local party = Party()
    assert(party:add(player))
    local battle
    if wild then
        battle = Battle(player, enemy, nil, { party = party })
    else
        local foes = Party()
        assert(foes:add(enemy))
        battle = Battle(player, enemy, "BLUE", { party = party, enemyParty = foes })
    end
    drain(battle)
    if battle:phase() ~= "command" then
        error("did not reach command: " .. tostring(battle:phase()) .. " " .. tostring(battle.message))
    end
    local roundJson = {}
    for _ = 1, rounds do
        if battle:phase() ~= "command" then break end
        accuracyRolls = 0
        local beforePlayer, beforeEnemy = player.hp, enemy.hp
        local text
        if battle.conditions:locked(player) or battle.conditions:mustRecharge(player) then
            battle:update()
            if battle:phase() == "script" then
                text = drain(battle)
            else
                text = ""
            end
        else
            local index = moveKey == "struggle" and 0 or 1
            local selected, reason = battle:selectMove(index)
            if not selected then error("select failed: " .. tostring(reason)) end
            text = drain(battle)
        end
        roundJson[#roundJson + 1] = string.format(
            "{\"dealt\":%d,\"hurt\":%d,\"phase\":%s,\"text\":%s}",
            beforeEnemy - enemy.hp, beforePlayer - player.hp, quote(battle:phase()), quote(text))
    end
    local pp = 0
    if moveKey ~= "struggle" then pp = player.pp[moveKey] or 0 end
    local flags = flagJson(battle, player, enemy):gsub("\"player_pp\":0", "\"player_pp\":" .. tostring(pp))
    return string.format(
        "{\"ok\":true,\"id\":%s,\"move\":%s,\"player\":%s,\"enemy\":%s,\"flags\":%s,\"rounds\":[%s]}",
        quote(opts.id or moveKey), quote(moveKey), monJson(player), monJson(enemy), flags, table.concat(roundJson, ","))
end

local function parse(line)
    local opts = {}
    for token in line:gmatch("%S+") do
        local key, value = token:match("^([^=]+)=(.*)$")
        if key then opts[key] = value end
    end
    return opts
end

local function emit(line)
    io.write(line, "\n")
    io.flush()
end

if MODE == "batch" then
    for line in io.lines() do
        if line:match("%S") then
            local ok, result = pcall(run, parse(line))
            if ok then
                emit(result)
            else
                local move = line:match("move=(%S+)") or ""
                emit(string.format("{\"ok\":false,\"move\":%s,\"error\":%s}", quote(move), quote(result)))
            end
        end
    end
else
    error("unknown mode " .. MODE)
end
"""


def move_host_source():
    beside = Path(__file__).with_name('move_behavior_host.lua')
    if beside.exists():
        return beside.read_text(encoding='utf-8')
    if not EMBEDDED_MOVE_HOST:
        raise RuntimeError('move behavior host is missing')
    return EMBEDDED_MOVE_HOST


def run_move_cases(lines):
    with tempfile.TemporaryDirectory() as folder:
        host = Path(folder) / 'move_behavior_host.lua'
        host.write_text(move_host_source(), encoding='utf-8')
        proc = subprocess.run(
            ['lua5.4', str(host), str(ROOT), 'batch'],
            input=''.join(line + '\n' for line in lines),
            text=True, capture_output=True, check=False,
        )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr[-800:] or proc.stdout[-800:])
    out = {}
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        out[row.get('id') or row.get('move')] = row
    return out


# Gen V chart. A missing pair is neutral. This is the Showdown table, not a
# call into the engine, so an engine chart edit cannot silently bless itself.
GEN5_CHART = {
    'normal': {'ghost': 0.0, 'rock': 0.5, 'steel': 0.5},
    'fire': {'bug': 2.0, 'dragon': 0.5, 'fire': 0.5, 'grass': 2.0, 'ice': 2.0, 'rock': 0.5, 'steel': 2.0, 'water': 0.5},
    'water': {'dragon': 0.5, 'fire': 2.0, 'grass': 0.5, 'ground': 2.0, 'rock': 2.0, 'water': 0.5},
    'electric': {'dragon': 0.5, 'electric': 0.5, 'flying': 2.0, 'grass': 0.5, 'ground': 0.0, 'water': 2.0},
    'grass': {'bug': 0.5, 'dragon': 0.5, 'fire': 0.5, 'flying': 0.5, 'grass': 0.5, 'ground': 2.0, 'poison': 0.5, 'rock': 2.0, 'steel': 0.5, 'water': 2.0},
    'ice': {'dragon': 2.0, 'fire': 0.5, 'flying': 2.0, 'grass': 2.0, 'ground': 2.0, 'ice': 0.5, 'steel': 0.5, 'water': 0.5},
    'fighting': {'bug': 0.5, 'dark': 2.0, 'flying': 0.5, 'ghost': 0.0, 'ice': 2.0, 'normal': 2.0, 'poison': 0.5, 'psychic': 0.5, 'rock': 2.0, 'steel': 2.0},
    'poison': {'ghost': 0.5, 'grass': 2.0, 'ground': 0.5, 'poison': 0.5, 'rock': 0.5, 'steel': 0.0},
    'ground': {'bug': 0.5, 'electric': 2.0, 'fire': 2.0, 'flying': 0.0, 'grass': 0.5, 'poison': 2.0, 'rock': 2.0, 'steel': 2.0},
    'flying': {'bug': 2.0, 'electric': 0.5, 'fighting': 2.0, 'grass': 2.0, 'rock': 0.5, 'steel': 0.5},
    'psychic': {'dark': 0.0, 'fighting': 2.0, 'poison': 2.0, 'psychic': 0.5, 'steel': 0.5},
    'bug': {'dark': 2.0, 'fighting': 0.5, 'fire': 0.5, 'flying': 0.5, 'ghost': 0.5, 'grass': 2.0, 'poison': 0.5, 'psychic': 2.0, 'steel': 0.5},
    'rock': {'bug': 2.0, 'fighting': 0.5, 'fire': 2.0, 'flying': 2.0, 'ground': 0.5, 'ice': 2.0, 'steel': 0.5},
    'ghost': {'dark': 0.5, 'ghost': 2.0, 'normal': 0.0, 'psychic': 2.0, 'steel': 0.5},
    'dragon': {'dragon': 2.0, 'steel': 0.5},
    'dark': {'dark': 0.5, 'fighting': 0.5, 'ghost': 2.0, 'psychic': 2.0, 'steel': 0.5},
    'steel': {'electric': 0.5, 'fire': 0.5, 'ice': 2.0, 'rock': 2.0, 'steel': 0.5, 'water': 0.5},
}


def gen5_effectiveness(attack, first, second):
    mult = GEN5_CHART.get(attack, {}).get(first, 1.0)
    if second:
        mult *= GEN5_CHART.get(attack, {}).get(second, 1.0)
    return mult


def gen5_other(base, level):
    return ((2 * base) * level) // 100 + 5


def gen5_hp(base, level):
    return ((2 * base) * level) // 100 + level + 10


def gen5_damage(level, power, attack, defense, stab, effectiveness):
    """Gen V damage at a 100 roll and no critical hit. Floor after each step."""
    if effectiveness == 0 or power <= 0:
        return 0
    base = math.floor(math.floor(math.floor(2 * level / 5 + 2) * power * attack / defense) / 50) + 2
    rolled = math.floor(base * 100 / 100)
    if stab:
        rolled = math.floor(rolled * 1.5)
    rolled = math.floor(rolled * effectiveness)
    return max(1, rolled)


class ReachableMoveBehaviorTests(unittest.TestCase):
    """One production battle per reachable move, checked against Gen V.

    The host's scripted rolls are part of the fixture: damage uses 100, a
    critical-hit roll misses, a 2-5 hit roll lands 2, and a chance roll of
    100 lets only a certain effect land. Accuracy is forced so the chance
    roll is not also the hit roll. Expectations are computed here from the
    species base stats and the type chart. They are not read back from
    calcDamage.
    """

    @classmethod
    def setUpClass(cls):
        from tools.verify_moves.parse_lua import read_moves
        cls.moves = read_moves()
        cls.moves.update(cls.field_moves())
        cls.species = cls.read_species()
        cls.weights = cls.read_weights()
        cls.source_flags = cls.read_source_flags()
        inventory = json.loads((ROOT / 'docs/validation/inventory-mechanics.json').read_text())
        cls.reachable = [entry['key'] for entry in inventory['entries'] if entry.get('kind') == 'move' and entry.get('reachable')]
        cls.level = 50

    @staticmethod
    def field_moves():
        text = (ROOT / 'Source/data/fieldMoveBattleData.lua').read_text(encoding='utf-8')
        required = (
            'moveData.flash = Move{ name="FLASH", type="normal", category="status", power=0',
            'moveData.fly = Move{ name="FLY", type="flying", category="physical", power=90',
            'chargeRule="fly"',
            'moveData.surf = Move{ name="SURF", type="water", category="special", power=95',
            'moveData.strength = Move{ name="STRENGTH", type="normal", category="physical", power=80',
        )
        missing = [line for line in required if line not in text]
        if missing:
            raise AssertionError('field move source drifted: ' + missing[0])
        blank = dict(effects=[], secondaries=[], ohko=False, drain=None, powerRule=None, damageRule=None,
                     selfDestruct=None, chargeRule=None, typeless=None, critStage=None, minHits=None, maxHits=None, priority=None)
        flash = dict(blank, name='FLASH', type='normal', category='status', power=0, accuracy=100, pp=20)
        flash['effects'] = [type('E', (), {'text': 'ModifyStat ( DEFENDER , "acc" , -1 )'})()]
        fly = dict(blank, name='FLY', type='flying', category='physical', power=90, accuracy=95, pp=15, chargeRule='fly')
        surf = dict(blank, name='SURF', type='water', category='special', power=95, accuracy=100, pp=15)
        strength = dict(blank, name='STRENGTH', type='normal', category='physical', power=80, accuracy=100, pp=15)
        return {'flash': flash, 'fly': fly, 'surf': surf, 'strength': strength}

    @staticmethod
    def read_species():
        text = (ROOT / 'Source/data/pokemon.lua').read_text(encoding='utf-8')
        found = {}
        pattern = re.compile(
            r'^\s{4}(\w+) = \{\n\s+name = "[^"]+", dex = \d+, type = "(\w+)", type2 = (?:"(\w+)"|nil),\n'
            r'\s+baseHP = (\d+), baseAtk = (\d+), baseDef = (\d+), baseSpA = (\d+), baseSpD = (\d+), baseSpe = (\d+)',
            re.M)
        for name, first, second, hp, atk, defn, spa, spd, spe in pattern.findall(text):
            found[name] = {
                'type': first, 'type2': second or None,
                'hp': int(hp), 'atk': int(atk), 'def': int(defn), 'spa': int(spa), 'spd': int(spd), 'spe': int(spe),
            }
        return found

    @staticmethod
    def read_weights():
        text = (ROOT / 'Source/battle/speciesWeight.lua').read_text(encoding='utf-8')
        return {name: int(value) for name, value in re.findall(r'^\s+(\w+) = (\d+),$', text, re.M)}

    @staticmethod
    def read_source_flags():
        flags = {}
        for line in (ROOT / 'Source/battle/moves.lua').read_text(encoding='utf-8').splitlines():
            match = re.search(r'name = "([^"]+)"', line)
            if not match:
                continue
            flags[match.group(1)] = {
                'recharge': 'recharge = true' in line or ', recharge' in line,
                'rampage': 'lockRule = "rampage"' in line,
            }
        return flags

    def stats_for(self, species):
        row = self.species[species]
        level = self.level
        return {
            'hp': gen5_hp(row['hp'], level),
            'atk': gen5_other(row['atk'], level),
            'def': gen5_other(row['def'], level),
            'spa': gen5_other(row['spa'], level),
            'spd': gen5_other(row['spd'], level),
            'spe': gen5_other(row['spe'], level),
            'type': row['type'], 'type2': row['type2'],
        }

    def effect_text(self, row):
        blobs = []
        for item in row.get('effects') or []:
            blobs.append(item.text if hasattr(item, 'text') else str(item))
        return '\n'.join(blobs)

    def stat_changes(self, row):
        changes = []
        for item in (row.get('effects') or []) + (row.get('secondaries') or []):
            text = item.text if hasattr(item, 'text') else str(item)
            chance = re.search(r'Chance \( (\d+) \)', text)
            if chance and int(chance.group(1)) < 100:
                continue
            for target, stat, delta in re.findall(r'ModifyStat \( (ATTACKER|DEFENDER) , "(\w+)" , (-?\d+) \)', text):
                changes.append((target, stat, int(delta)))
        return changes

    def power_of(self, key, row, defender):
        if row.get('powerRule') == 'lowKick':
            weight = self.weights[defender]
            if weight >= 2000:
                return 120
            if weight >= 1000:
                return 100
            if weight >= 500:
                return 80
            if weight >= 250:
                return 60
            if weight >= 100:
                return 40
            return 20
        return row.get('power') or 0

    def hit_damage(self, key, row, attacker, defender):
        offense = self.stats_for(attacker)
        defense = self.stats_for(defender)
        power = self.power_of(key, row, defender)
        physical = row.get('category') == 'physical'
        attack = offense['atk'] if physical else offense['spa']
        defend = defense['def'] if physical else defense['spd']
        stab = (not row.get('typeless')) and row.get('type') in (offense['type'], offense['type2'])
        effect = 1.0 if row.get('typeless') else gen5_effectiveness(row.get('type'), defense['type'], defense['type2'])
        per_hit = gen5_damage(self.level, power, attack, defend, stab, effect)
        hits = 1
        low, high = row.get('minHits'), row.get('maxHits')
        if low and high and high > 1:
            hits = 2 if (low == 2 and high == 5) or low == high == 2 else low
        return per_hit, hits, effect

    def request_for(self, key, row):
        """The battle that makes this move's Gen V result observable."""
        attacker, defender, enemy = 'snorlax', 'snorlax', 'splash'
        rounds, player_hp, enemy_status, player_first, wild = 1, None, None, None, None
        flags = self.source_flags.get(row.get('name'), {})
        text = self.effect_text(row)
        poison_status = any(name in text for name in ('"poison"', '"badPoison"')) and 'ApplyStatus' in text
        ghost_damage = row.get('type') == 'ghost' and row.get('category') != 'status'
        if poison_status:
            defender = 'magikarp'
        elif ghost_damage or key in ('lick', 'nightShade'):
            defender = 'hypno'
        elif row.get('selfDestruct'):
            defender = 'cloyster'
        if key in ('fly', 'dig'):
            rounds, enemy = 2, 'tackle'
        elif key in ('skyAttack', 'razorWind'):
            rounds, enemy = 2, 'tackle'
        elif row.get('chargeRule') in ('solarBeam', 'skullBash', 'fly') or flags.get('recharge') or flags.get('rampage'):
            rounds = 2
        elif key == 'bide':
            rounds, enemy = 3, 'pound'
        elif key == 'counter':
            enemy = 'tackle'
        elif key == 'mirrorMove':
            enemy, player_first = 'tackle', '0'
        elif key == 'mimic':
            enemy = 'tackle'
        elif key == 'disable':
            player_first = '0'
        elif key == 'haze':
            enemy, player_first = 'growl', '0'
        elif key == 'conversion':
            attacker = 'magikarp'
        elif key == 'transform':
            defender = 'magikarp'
        elif key == 'dreamEater':
            enemy_status, player_hp = 'sleep', '50'
        elif key in ('rest', 'recover', 'softBoiled') or 'Heal (' in text:
            player_hp = '100'
        elif key == 'leechSeed' or (row.get('drain') or 0) > 0:
            player_hp = '50'
        parts = [f'id={key}', f'move={key}', f'attacker={attacker}', f'defender={defender}', f'enemy={enemy}', f'rounds={rounds}']
        if player_hp:
            parts.append('player_hp=' + player_hp)
        if enemy_status:
            parts.append('enemy_status=' + enemy_status)
        if player_first:
            parts.append('player_first=' + player_first)
        if wild:
            parts.append('wild=' + wild)
        return ' '.join(parts)

    def expected_loss(self, key, row, defender_species):
        per_hit, hits, _effect = self.hit_damage(key, row, 'snorlax', defender_species)
        hp = self.stats_for(defender_species)['hp']
        dealt = min(hp, per_hit * hits)
        survived = dealt < hp
        text = self.effect_text(row)
        if survived and 'PartialTrapEffect' in text:
            dealt += max(1, math.floor(hp / 16))
        return dealt, per_hit

    def assert_case(self, key, row, result):
        self.assertTrue(result.get('ok'), result.get('error'))
        self.assertEqual(result['rounds'] and len(result['rounds']), len(result['rounds']))
        text = '\n'.join(item['text'] for item in result['rounds'])
        dealt = [item['dealt'] for item in result['rounds']]
        hurt = [item['hurt'] for item in result['rounds']]
        flags = self.source_flags.get(row.get('name'), {})
        if key == 'bide':
            pound, _hits, _effect = self.hit_damage('pound', self.moves['pound'], 'snorlax', 'snorlax')
            self.assertEqual(hurt, [pound, pound, pound])
            self.assertEqual(dealt, [0, 0, pound * 4])
            self.assertIn('unleashed energy', text)
        elif key == 'counter':
            tackle, _hits, _effect = self.hit_damage('tackle', self.moves['tackle'], 'snorlax', 'snorlax')
            self.assertEqual(hurt[0], tackle)
            self.assertEqual(dealt[0], tackle * 2)
        elif key == 'protect':
            self.assertEqual(dealt, [0])
            self.assertEqual(hurt, [0])
            self.assertIn('protected itself', text)
        elif key in ('solarBeam', 'skullBash') or row.get('chargeRule') in ('solarBeam', 'skullBash', 'fly') or key in ('fly', 'dig', 'skyAttack', 'razorWind'):
            release, _per = self.expected_loss(key, row, 'snorlax')
            tackle, _t_hits, _t_effect = self.hit_damage('tackle', self.moves['tackle'], 'snorlax', 'snorlax')
            self.assertEqual(dealt[0], 0)
            self.assertEqual(dealt[1], release)
            if key in ('fly', 'dig'):
                self.assertEqual(hurt[0], 0)
                self.assertEqual(hurt[1], tackle)
            elif key in ('skyAttack', 'razorWind'):
                self.assertEqual(hurt, [tackle, tackle])
            else:
                self.assertEqual(hurt, [0, 0])
            if key == 'skullBash':
                self.assertEqual(result['player']['stages']['def'], 1)
                self.assertIn('lowered its head', text)
            if key == 'solarBeam':
                self.assertIn('took in sunlight', text)
        elif flags.get('recharge'):
            damage, _per = self.expected_loss(key, row, 'snorlax')
            self.assertEqual(dealt, [damage, 0])
            self.assertIn('must recharge', text)
        elif flags.get('rampage'):
            per_hit, _hits, _effect = self.hit_damage(key, row, 'snorlax', 'snorlax')
            hp = self.stats_for('snorlax')['hp']
            first = min(hp, per_hit)
            second = min(hp - first, per_hit)
            self.assertEqual(dealt, [first, second])
            self.assertIn('became confused', text)
            # Duration roll is 4. The user does not act again, so it stays 4.
            self.assertEqual(result['player']['confusion'], 4)
        elif key == 'struggle':
            damage, _per = self.expected_loss(key, row, 'snorlax')
            recoil = max(1, math.floor(self.stats_for('snorlax')['hp'] / 4 + 0.5))
            self.assertEqual(dealt, [damage])
            self.assertEqual(hurt, [recoil])
        elif row.get('selfDestruct'):
            damage, _per = self.expected_loss(key, row, 'cloyster')
            self.assertLess(damage, self.stats_for('cloyster')['hp'])
            self.assertEqual(dealt, [damage])
            self.assertEqual(result['player']['hp'], 0)
        elif row.get('ohko'):
            self.assertEqual(result['enemy']['hp'], 0)
            self.assertEqual(dealt, [self.stats_for('snorlax')['hp']])
            self.assertIn('one-hit KO', text)
        elif key == 'metronome':
            absorb, _hits, _effect = self.hit_damage('absorb', self.moves['absorb'], 'snorlax', 'snorlax')
            self.assertIn('ABSORB', text)
            self.assertEqual(dealt, [absorb])
        elif key == 'mirrorMove':
            tackle, _hits, _effect = self.hit_damage('tackle', self.moves['tackle'], 'snorlax', 'snorlax')
            self.assertEqual(dealt, [tackle])
            self.assertEqual(hurt, [tackle])
            self.assertIn('TACKLE', text)
        elif key == 'transform':
            self.assertIn('transformed into MAGIKARP', text)
            self.assertEqual(result['flags']['type1'], 'water')
        elif key == 'mimic':
            self.assertIn('learned TACKLE', text)
        elif key == 'disable':
            self.assertIn('was disabled', text)
        elif key == 'conversion':
            self.assertIn('NORMAL type', text)
            self.assertEqual(result['flags']['type1'], 'normal')
        elif key == 'teleport':
            self.assertIn('But it failed', text)
            self.assertEqual(result['rounds'][0]['phase'], 'command')
        elif key in ('whirlwind', 'roar'):
            self.assertIn('But it failed', text)
        elif key == 'haze':
            self.assertIn('ATTACK fell', text)
            self.assertIn('All stat changes were eliminated', text)
            self.assertEqual(result['player']['stages']['atk'], 0)
        elif key == 'splash':
            self.assertIn('nothing happened', text)
            self.assertEqual(dealt, [0])
        elif key == 'dreamEater':
            damage, _per = self.expected_loss(key, row, 'snorlax')
            heal = max(1, math.floor(damage * 50 / 100 + 0.5))
            self.assertEqual(dealt, [damage])
            self.assertEqual(hurt, [-heal])
            self.assertEqual(result['enemy']['status'], 'sleep')
        elif key == 'rest':
            hp = self.stats_for('snorlax')['hp']
            self.assertEqual(hurt, [-(hp - 100)])
            self.assertEqual(result['player']['hp'], hp)
            self.assertEqual(result['player']['status'], 'sleep')
        elif key == 'leechSeed':
            hp = self.stats_for('snorlax')['hp']
            sap = max(1, math.floor(hp / 8))
            self.assertEqual(dealt, [sap])
            self.assertEqual(hurt, [-sap])
            self.assertTrue(result['flags']['enemy_seed'])
        elif 'DirectDamage' in self.effect_text(row) or 'PsywaveDamage' in self.effect_text(row):
            self.assert_fixed(key, row, result)
        elif (row.get('power') or 0) > 0 or row.get('powerRule'):
            defender = 'hypno' if key in ('lick', 'nightShade') else 'snorlax'
            damage, _per = self.expected_loss(key, row, defender)
            self.assertLess(damage, self.stats_for(defender)['hp'])
            self.assertEqual(dealt, [damage])
            drain = row.get('drain') or 0
            if drain > 0:
                heal = max(1, math.floor(damage * drain / 100 + 0.5))
                self.assertEqual(hurt, [-heal])
            elif drain < 0:
                recoil = max(1, math.floor(damage * -drain / 100 + 0.5))
                self.assertEqual(hurt, [recoil])
            else:
                self.assertEqual(hurt, [0])
            self.assert_status_and_stages(key, row, result, damaging=True)
        else:
            self.assert_status_move(key, row, result)
        if key not in ('struggle', 'transform', 'mimic'):
            self.assertEqual(result['flags']['player_pp'], row['pp'] - 1, key)

    def assert_fixed(self, key, row, result):
        text = self.effect_text(row)
        defender = 'hypno' if row.get('type') == 'ghost' else 'snorlax'
        hp = self.stats_for(defender)['hp']
        if 'PsywaveDamage' in text:
            expected = self.level
        elif 'LevelOf' in text:
            expected = self.level
        elif 'Product ( CurrentHPOf' in text:
            expected = math.floor(hp * 0.5)
        else:
            number = re.search(r'DirectDamage \( DEFENDER , (\d+) \)', text)
            self.assertIsNotNone(number, key)
            expected = int(number.group(1))
        effect = gen5_effectiveness(row.get('type'), self.stats_for(defender)['type'], self.stats_for(defender)['type2'])
        if effect == 0:
            expected = 0
        self.assertEqual(result['rounds'][0]['dealt'], expected, key)
        self.assertLess(expected, hp)

    def assert_status_and_stages(self, key, row, result, damaging):
        player = {'atk': 0, 'def': 0, 'spa': 0, 'spd': 0, 'spe': 0, 'acc': 0, 'eva': 0}
        enemy = dict(player)
        for target, stat, delta in self.stat_changes(row):
            bucket = player if target == 'ATTACKER' else enemy
            bucket[stat] = max(-6, min(6, bucket[stat] + delta))
        if key == 'skullBash':
            player['def'] = 1
        self.assertEqual(result['player']['stages'], player, key)
        self.assertEqual(result['enemy']['stages'], enemy, key)
        blob = self.effect_text(row)
        status = None
        for name in ('badPoison', 'poison', 'burn', 'paralyze', 'sleep', 'freeze'):
            if f'ApplyStatus ( DEFENDER , "{name}" )' in blob:
                status = name
        if not damaging:
            self.assertEqual(result['enemy']['status'], status or '')
        elif status is None:
            self.assertEqual(result['enemy']['status'], '')
        if 'ApplyStatus ( DEFENDER , "confuse" )' in blob:
            # Duration roll is 4. The foe then acts, which spends one turn.
            self.assertEqual(result['enemy']['confusion'], 3)
        else:
            self.assertEqual(result['enemy']['confusion'], 0)
        for flag, kind in (('reflect', 'reflect'), ('light_screen', 'lightScreen'), ('mist', 'mist')):
            if f'SideConditionEffect ( "{kind}" )' in blob:
                self.assertEqual(result['flags'][flag], 4, key)
        if 'FocusEnergyEffect' in blob:
            self.assertTrue(result['flags']['focus_energy'])
        if 'MinimizeEffect' in blob:
            self.assertTrue(result['flags']['minimize'])
        if 'DefenseCurlEffect' in blob:
            self.assertTrue(result['flags']['defense_curl'])
        if 'RageEffect' in blob:
            self.assertTrue(result['flags']['rage'])
        if 'SubstituteEffect' in blob:
            cost = self.stats_for('snorlax')['hp'] // 4
            self.assertEqual(result['flags']['substitute'], cost)
            self.assertEqual(result['player']['hp'], self.stats_for('snorlax')['hp'] - cost)

    def assert_status_move(self, key, row, result):
        blob = self.effect_text(row)
        dealt = result['rounds'][0]['dealt']
        hurt = result['rounds'][0]['hurt']
        if 'Heal (' in blob:
            fraction = float(re.search(r', (0\.\d+) \)', blob).group(1))
            hp = self.stats_for('snorlax')['hp']
            heal = min(hp - 100, math.floor(hp * fraction))
            self.assertEqual(hurt, -heal, key)
            self.assertEqual(dealt, 0)
        elif 'SubstituteEffect' in blob:
            self.assertEqual(dealt, 0)
        else:
            chip = 0
            defender = 'magikarp' if ('"poison"' in blob or '"badPoison"' in blob) else 'snorlax'
            hp = self.stats_for(defender)['hp']
            if '"badPoison"' in blob:
                chip = max(1, hp // 16)
            elif '"poison"' in blob or '"burn"' in blob:
                chip = max(1, math.floor(hp / 8))
            self.assertEqual(dealt, chip, key)
            self.assertEqual(hurt, 0, key)
        self.assert_status_and_stages(key, row, result, damaging=False)

    def test_each_reachable_move_matches_its_gen5_result(self):
        lines = []
        order = []
        for key in self.reachable:
            row = self.moves[key]
            lines.append(self.request_for(key, row))
            order.append(key)
        lines.append('id=teleport-wild move=teleport wild=1')
        lines.append('id=dream-awake move=dreamEater')
        results = run_move_cases(lines)
        for key in order:
            with self.subTest(move=key):
                self.assert_case(key, self.moves[key], results[key])
        wild = results['teleport-wild']
        self.assertTrue(wild['ok'], wild.get('error'))
        self.assertIn('fled', wild['rounds'][0]['text'])
        awake = results['dream-awake']
        self.assertTrue(awake['ok'], awake.get('error'))
        self.assertIn('But it failed', awake['rounds'][0]['text'])
        self.assertEqual(awake['rounds'][0]['dealt'], 0)

    # fresh-proof-protect-start
    def test_fresh_protect_blocks_the_incoming_hit(self):
        # Gen V Protect, first use, blocks Tackle. Both sides lose 0 HP.
        result = run_move_cases(['id=protect move=protect enemy=tackle'])['protect']
        self.assertTrue(result['ok'], result.get('error'))
        self.assertEqual(result['rounds'][0]['dealt'], 0)
        self.assertEqual(result['rounds'][0]['hurt'], 0)
        self.assertIn('protected itself', result['rounds'][0]['text'])
    # fresh-proof-protect-end

    # fresh-proof-solarbeam-start
    def test_fresh_solar_beam_charges_then_deals_34(self):
        # Level 50 Snorlax, roll 100, no crit, no weather. Grass special 120
        # uses 70 SpA against 115 SpD: floor(floor(22*120*70/115)/50)+2 = 34.
        result = run_move_cases(['id=solarBeam move=solarBeam rounds=2'])['solarBeam']
        self.assertTrue(result['ok'], result.get('error'))
        self.assertEqual([item['dealt'] for item in result['rounds']], [0, 34])
        self.assertIn('took in sunlight', result['rounds'][0]['text'])
    # fresh-proof-solarbeam-end

    # fresh-proof-skullbash-start
    def test_fresh_skull_bash_raises_defense_then_deals_111(self):
        # Same fixture. Physical 100 with STAB: floor(74*1.5) = 111.
        # The charge raises Defense by 1 and the release does not raise it again.
        result = run_move_cases(['id=skullBash move=skullBash rounds=2'])['skullBash']
        self.assertTrue(result['ok'], result.get('error'))
        self.assertEqual([item['dealt'] for item in result['rounds']], [0, 111])
        self.assertEqual(result['player']['stages']['def'], 1)
        self.assertIn('lowered its head', result['rounds'][0]['text'])
    # fresh-proof-skullbash-end

    # fresh-proof-bide-start
    def test_fresh_bide_returns_double_the_stored_hits(self):
        # Pound at this fixture is 45. Two stored hits and a same-round third
        # Pound: the release is 2*(45+45) = 180, and the third Pound still lands.
        result = run_move_cases(['id=bide move=bide enemy=pound rounds=3'])['bide']
        self.assertTrue(result['ok'], result.get('error'))
        self.assertEqual([item['hurt'] for item in result['rounds']], [45, 45, 45])
        self.assertEqual([item['dealt'] for item in result['rounds']], [0, 0, 180])
        self.assertIn('unleashed energy', result['rounds'][2]['text'])
    # fresh-proof-bide-end

    def test_ally_switch_priority_is_recorded_for_move_data(self):
        # Ally Switch priority pinned at 2, Gen V target is +1.
        # Unreachable in Kanto. Gen V priority is +1. The generated row is 2.
        # MOVE-DATA owns moves.lua, so this lane records the row and does not edit it.
        row = self.moves['allySwitch']
        inventory = json.loads((ROOT / 'docs/validation/inventory-mechanics.json').read_text())
        entry = next(item for item in inventory['entries'] if item.get('key') == 'allySwitch')
        self.assertFalse(entry.get('reachable'))
        self.assertEqual(row.get('priority'), 2)


if __name__ == '__main__':
    unittest.main()
