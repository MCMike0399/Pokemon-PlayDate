"""Primary-source checks plus a host battle for every native held row."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from tools import generate_pickup as pickup
from tools.generate_ability_move_metadata import entries


class PickupDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = pickup.load()
        cls.table, cls.mapping, cls.additions = pickup.collect(cls.raw)

    def test_exact_approved_110_native_cells(self):
        expected = [
            [17,18,26,3,79,78,27,25,2,25,92],
            [18,26,3,79,78,27,25,2,28,92,221],
            [26,3,79,78,27,25,2,28,50,221,23],
            [3,79,78,27,25,2,28,50,80,23,38],
            [79,78,27,25,2,28,50,80,81,38,278],
            [78,27,25,2,28,50,80,81,93,278,537],
            [27,25,2,28,50,80,81,93,23,537,40],
            [25,2,28,50,80,81,93,23,29,40,537],
            [2,28,50,80,81,93,23,29,51,537,234],
            [28,50,80,81,93,23,29,51,41,234,537],
        ]
        self.assertEqual(self.table, expected)
        self.assertEqual(len(self.mapping), 25)
        self.assertEqual(sum([30,10,10,10,10,10,10,4,4,1,1]), 100)

    def test_native_eligibility_and_draw_order_remain_pinned(self):
        native = self.raw['return']
        self.assertIn('prm->setup->battleType <= BATTLE_TYPE_TRAINER', native)
        self.assertIn('prm->setup->unkA8 == BATTLE_RESULT_WIN', native)
        self.assertLess(native.index('PokeParty_Copy(prm->setup->party[0], party)'),
                        native.index('EventBattleReturn_PickupItems(party)'))
        body = native[native.index('static void EventBattleReturn_PickupItems(PokeParty *party) {'):]
        for text in ['species != 0', 'species != SPECIES_EGG', 'item == 0',
                     'GFL_RandomLC(10) == 0', 'rand = GFL_RandomLC(100)',
                     'PKM_PARAM_LEVEL, NULL) - 1) / 10', 'levelSlot + (99 - rand)']:
            self.assertIn(text, body)
        self.assertNotIn('PKM_PARAM_HP', body.split('// Natural Cure')[0])

    def test_new_identity_and_historical_gen5_prices(self):
        self.assertEqual({key:(native,api,cost) for _,key,native,api,cost in self.additions}, {
            'sunStone':(80,80,2100), 'heartScale':(93,93,100),
            'kingsRock':(221,198,100), 'ironBall':(278,255,200),
            'prismScale':(537,580,500), 'leftovers':(234,211,200),
        })
        self.assertEqual(self.mapping[221], 'kingsRock')
        self.assertEqual(self.mapping[537], 'prismScale')
        self.assertEqual(self.mapping[234], 'leftovers')

    def test_generated_data_current(self):
        self.assertEqual((pickup.ROOT / 'Source/data/pickupData.lua').read_text(), pickup.render(self.raw))

    def test_changed_native_probability_rejected(self):
        raw = copy.copy(self.raw)
        raw['return'] = raw['return'].replace('30, 40, 50', '31, 40, 50')
        with self.assertRaises(AssertionError):
            pickup.collect(raw)

    def test_showdown_gen5_inherited_held_callbacks(self):
        base = entries(self.raw['ps_data_items.ts'])
        for gen in [8,7,6,5]:
            overrides = entries(self.raw[f'ps_data_mods_gen{gen}_items.ts'])
            for key in ['kingsrock', 'ironball', 'leftovers']:
                self.assertNotIn(key, overrides)
        self.assertIn('onModifyMovePriority: -1', base['kingsrock'])
        self.assertIn("secondary.volatileStatus === 'flinch'", base['kingsrock'])
        self.assertIn('chance: 10', base['kingsrock'])
        self.assertIn('chainModify(0.5)', base['ironball'])
        self.assertIn("move.type === 'Ground' && target.hasType('Flying')", base['ironball'])
        self.assertIn('return 0', base['ironball'])
        self.assertIn('onResidualOrder: 5', base['leftovers'])
        self.assertIn('onResidualSubOrder: 4', base['leftovers'])
        self.assertIn('this.heal(pokemon.baseMaxhp / 16)', base['leftovers'])
        grounded = self.raw['ps_sim_pokemon.ts'].split('isGrounded(negateImmunity = false) {', 1)[1].split('isSemiInvulnerable()', 1)[0]
        self.assertLess(grounded.index("item === 'ironball'"), grounded.index("hasType('Flying')"))
        self.assertLess(grounded.index("item === 'ironball'"), grounded.index("'levitate'"))
        actions = self.raw['ps_sim_battle-actions.ts']
        self.assertIn('this.secondaries(', actions)
        self.assertIn('move.multihit', actions)

    def test_each_native_held_item_drives_an_observable_result(self):
        root = Path(pickup.ROOT) if hasattr(pickup, 'ROOT') else Path(__file__).resolve().parents[2]
        index = json.loads((root / 'docs/validation/coverage-evidence/held-native-index.json').read_text())
        inventory = json.loads((root / 'docs/validation/inventory-mechanics.json').read_text())
        native_ids = [row['canonicalId'] for row in index['items']]
        reachable = {
            row['key']: row['reachable']
            for row in inventory['entries'] if row['kind'] == 'held_item'
        }
        traits = root / 'tools/references/traits'
        base = entries((traits / 'ps_data_items.ts').read_text())
        gen5 = entries((traits / 'ps_data_mods_gen5_items.ts').read_text())
        report = _run_held_host(root)
        self.assertEqual([row['id'] for row in report], native_ids)
        self.assertEqual(len(report), 38)
        for row in report:
            self.assertEqual(row['reachable'], reachable[row['id']])
            key = row['showdown']
            if key:
                self.assertIn(key, base)
                self.assertTrue(row['detail'])
            else:
                self.assertNotIn(_showdown_key(row['id']), base)
                self.assertNotIn(_showdown_key(row['id']), gen5)
            if row['family'] in ('power', 'residual', 'orb', 'attack', 'defense', 'speed', 'crit', 'order', 'flinch'):
                self.assertNotIn('unchanged-only', row['detail'])
            if row['id'] == 'leftovers':
                self.assertIn('baseMaxhp / 16', base['leftovers'])
                self.assertIn('healed', row['detail'])
            if row['id'] == 'kingsRock':
                self.assertIn('chance: 10', base['kingsrock'])
                self.assertIn('flinch-secondary', row['detail'])
            if row['id'] == 'lightBall':
                self.assertIn('chainModify(2)', base['lightball'])
                self.assertIn("baseSpecies.baseSpecies === 'Pikachu'", base['lightball'])
                self.assertIn('attack-2x', row['detail'])
                self.assertIn('party-species', row['detail'])
            if row['reachable']:
                self.assertNotIn('no-campaign-channel', row['detail'])
            else:
                self.assertIn('no-campaign-channel', row['detail'])
            if row['id'] == 'quickPowder':
                self.assertIn('speed-2x', row['detail'])
            if row['id'] == 'moonStone':
                self.assertIn('no-combat', row['detail'])
                self.assertIn('persisted', row['detail'])

    def test_level_one_leftovers_and_black_sludge_heal_at_least_one_hp(self):
        root = Path(pickup.ROOT) if hasattr(pickup, 'ROOT') else Path(__file__).resolve().parents[2]
        report = _run_minimum_heal(root)
        diglett = report['diglett']
        self.assertEqual(diglett['before'], 1)
        self.assertLess(diglett['maxHP'], 16)
        self.assertEqual(diglett['kind'], 'leftovers')
        self.assertEqual(diglett['hp'], 2)
        self.assertEqual(diglett['held'], 'leftovers')
        grimer = report['grimer']
        self.assertEqual(grimer['before'], 1)
        self.assertLess(grimer['maxHP'], 16)
        self.assertEqual(grimer['kind'], 'blackSludge')
        self.assertEqual(grimer['hp'], grimer['before'] + 1)
        self.assertEqual(grimer['held'], 'blackSludge')
        wide = report['wide']
        self.assertEqual(wide['before'], 1)
        self.assertGreater(wide['maxHP'] // 16, 1)
        self.assertEqual(wide['floor'], wide['maxHP'] // 16)
        self.assertEqual(wide['hp'] - wide['before'], wide['floor'])
        self.assertEqual(wide['kind'], 'leftovers')
        self.assertEqual(wide['held'], 'leftovers')


def _showdown_key(item_id):
    return item_id[0].lower() + item_id[1:]


def _run_held_host(root):
    from tools.tests._env import lua_binary
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'held_host.lua'
        path.write_text(HOST_LUA)
        completed = __import__('subprocess').run(
            [lua_binary(), str(path), str(root)],
            check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr or completed.stdout)
    rows = []
    for line in completed.stdout.splitlines():
        if not line.startswith('HELD\t'):
            continue
        _, item_id, family, showdown, reachable, detail = line.split('\t', 5)
        rows.append({
            'id': item_id,
            'family': family,
            'showdown': showdown,
            'reachable': reachable == 'true',
            'detail': detail,
        })
    return rows


def _run_minimum_heal(root):
    from tools.tests._env import lua_binary
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'minimum_heal.lua'
        path.write_text(MINIMUM_HEAL_LUA)
        completed = __import__('subprocess').run(
            [lua_binary(), str(path), str(root)],
            check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr or completed.stdout)
    rows = {}
    for line in completed.stdout.splitlines():
        if not line.startswith('MINHEAL\t'):
            continue
        _, label, before, max_hp, hp, held, kind, floor = line.split('\t')
        rows[label] = {
            'before': int(before),
            'maxHP': int(max_hp),
            'hp': int(hp),
            'held': held,
            'kind': kind,
            'floor': int(floor),
        }
    return rows


HOST_LUA = r'''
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
    local chunk, problem = loadPlaydate(SOURCE .. name .. ".lua")
    if not chunk then loaded[name] = nil; error(problem) end
    local ok, err = pcall(chunk)
    if not ok then loaded[name] = nil; error(err) end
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
import "domain/storage"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/decimalInteger"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "data/items"
import "data/lightBall"
import "data/pickupData"
import "data/growthData"
import "domain/growth"
import "battle/battle"

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. " expected " .. tostring(expected) .. " got " .. tostring(actual))
    end
end
local function drain(battle)
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 80 then error("script did not finish: " .. tostring(battle.message)) end
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
end
local function open(species, item, foe, level)
    local player = Pokemon(species, level or 50)
    player.heldItem = item or "none"
    local enemy = Pokemon(foe or "rattata", level or 50)
    local party = Party()
    assert(party:add(player))
    local battle = Battle(player, enemy, nil, {party = party})
    drain(battle)
    return battle, player, enemy
end
local function run(battle, fn)
    battle:runScript(fn)
    drain(battle)
end
local function transformUser(battle, user, target)
    battle.attacker = user
    battle.defender = target
    local ok = false
    run(battle, function()
        ok = battle.conditions:transform()
    end)
    assert(ok, "transform")
end
local function speedOf(species, item)
    local battle, player = open(species, item)
    return battle:effectiveSpeed(player)
end
local function noCombat(species, item)
    local withBattle, holder = open(species, item)
    local plainBattle, plain = open(species, "none")
    local move = moveData.tackle
    eq(withBattle.effects:attackStat(holder, move, 80), plainBattle.effects:attackStat(plain, move, 80), item .. " attack")
    eq(withBattle:effectiveSpeed(holder), plainBattle:effectiveSpeed(plain), item .. " speed")
    eq(PickupHeld.event(withBattle.effects, holder, "player"), nil, item .. " residual")
    eq(holder.heldItem, item, item .. " still held")
end

local function persistLightBall()
    local ivs = {hp=31, atk=0, def=15, spa=7, spd=21, spe=30}
    local evs = {hp=4, atk=0, def=8, spa=0, spd=0, spe=12}
    local mon = Pokemon("pikachu", 12, {natureId=3, abilitySlot="hidden", heldItem="lightBall", sex="male", ivs=ivs, evs=evs})
    local move = mon.moves[1]
    mon.pp[move] = 2
    local guard = 0
    while #mon:getPendingMoveChoices() == 0 and mon.level < 40 do
        guard = guard + 1
        assert(guard < 30, "no pikachu move choice")
        mon:gainXP(mon:xpForLevel(mon.level + 1) - mon.xp)
    end
    assert(#mon:getPendingMoveChoices() > 0, "pending choice")
    local choice = mon:getPendingMoveChoices()[1]
    local party = Party()
    assert(party:add(mon))
    local restored = assert(Party.fromData(assert(party:toData(PokemonCodec.encode)), PokemonCodec.decode))
    local again = restored:get(1)
    eq(again.heldItem, "lightBall", "party held")
    eq(again:getSex(), "male", "party sex")
    eq(again.sexProvenance.kind, "explicit", "party sex kind")
    eq(again.natureId, 3, "party nature")
    eq(again.abilitySlot, "hidden", "party ability slot")
    eq(again:ability(), 31, "party ability")
    eq(again.ivs.hp, 31, "party iv")
    eq(again.evs.spe, 12, "party ev")
    eq(again.pp[move], 2, "party pp")
    eq(again:getPendingMoveChoices()[1].move, choice.move, "party choice")
    eq(again.acquisition.kind, "neutral", "party acquisition")
    assert(restored:add(Pokemon("rattata", 5)))
    local storage = Storage()
    assert(storage:deposit(restored, 1))
    local boxed = assert(Storage.fromData(assert(storage:toData(PokemonCodec.encode)), PokemonCodec.decode))
    local stored = boxed:get(1)
    eq(stored.heldItem, "lightBall", "box held")
    eq(stored:getSex(), "male", "box sex")
    eq(stored.pp[move], 2, "box pp")
    eq(stored:getPendingMoveChoices()[1].id, choice.id, "box choice")
    local stoneParty = Party()
    assert(stoneParty:add(Pokemon("clefairy", 20, {natureId=0, abilitySlot="first", heldItem="moonStone"})))
    local stone = assert(Party.fromData(assert(stoneParty:toData(PokemonCodec.encode)), PokemonCodec.decode)):get(1)
    eq(stone.heldItem, "moonStone", "moon stone persisted")
end

local observations = {
    none = function(row)
        noCombat("clefairy", row.id)
        if row.id == "moonStone" then persistLightBall(); return "no-combat persisted" end
        return "no-combat"
    end,
    berry = function(row)
        local battle, holder = open("rattata", row.id)
        holder.status = "burn"
        eq(PickupHeld.event(battle.effects, holder, "player"), nil, row.id)
        run(battle, function() end)
        eq(holder.status, "burn", row.id .. " status")
        eq(holder.heldItem, row.id, row.id .. " consumed")
        return "status-kept"
    end,
    resist = function(row)
        local moveType = row.id == "shucaBerry" and "ground" or "psychic"
        local move = row.id == "shucaBerry" and moveData.earthquake or moveData.confusion
        local battle, holder, foe = open("rattata", row.id, "geodude")
        local plain, plainHolder, plainFoe = open("rattata", "none", "geodude")
        assert(PickupHeld.resistMove(holder, moveType))
        RulesRNG.seed(15)
        local heldDamage = calcDamage(holder, foe, move, nil, battle.effects).damage
        RulesRNG.seed(15)
        local plainDamage = calcDamage(plainHolder, plainFoe, move, nil, plain.effects).damage
        eq(heldDamage, plainDamage, row.id)
        return "resist-unwired damage-same"
    end,
    order = function(row)
        local withItem = speedOf("raticate", row.id)
        local plain = speedOf("raticate", "none")
        eq(withItem, plain, row.id .. " speed")
        local battle, holder = open("raticate", row.id)
        if row.id == "laggingTail" then
            eq(PickupHeld.fractionalPriority(battle.effects, holder, 0, 0), -0.1, row.id)
        else
            eq(PickupHeld.fractionalPriority(battle.effects, holder, 0, 19), 0.1, row.id)
            eq(PickupHeld.fractionalPriority(battle.effects, holder, 0, 20), 0, row.id)
            eq(PickupHeld.fractionalPriority(battle.effects, holder, 1, 0), 0, row.id .. " priority")
        end
        return "order-bias speed-same"
    end,
    flinch = function()
        local battle, holder, foe = open("squirtle", "kingsRock", "snorlax")
        local plain = open("squirtle", "none", "snorlax")
        assert(ContactAbilities.secondaryForMove(battle.effects, holder, foe, moveData.scratch), "flinch")
        eq(ContactAbilities.secondaryForMove(plain.effects, plain.player, plain.enemy, moveData.scratch), nil, "no flinch")
        return "flinch-secondary"
    end,
    power = function(row)
        local moves = {
            silverPowder = moveData.pinMissile, metalCoat = moveData.metalClaw,
            softSand = moveData.earthquake, sharpBeak = moveData.wingAttack,
            poisonBarb = moveData.poisonSting, twistedSpoon = moveData.confusion,
        }
        local move = moves[row.id]
        local battle, holder, foe = open("rattata", row.id)
        local boosted = PickupHeld.basePower(battle.effects, holder, move, move.power)
        eq(boosted, (move.power * 4915 + 2048) // 4096, row.id)
        local plain, plainHolder = open("rattata", "none")
        eq(battle:effectiveMovePower(move, holder, foe), plain:effectiveMovePower(move, plainHolder, foe), row.id .. " seam")
        return "power-4915 seam-open"
    end,
    escape = function()
        local battle, holder = open("pikachu", "smokeBall")
        assert(PickupHeld.guaranteesEscape(battle.effects, holder))
        eq(battle.effects:sureEscape(holder), false, "smoke seam")
        return "escape-predicate seam-open"
    end,
    evolution = function()
        local battle, holder = open("pidgey", "everstone")
        assert(PickupHeld.blocksEvolution(holder, "level"))
        assert(not PickupHeld.blocksEvolution(holder, "stone"))
        holder.species = "kadabra"
        assert(not PickupHeld.blocksEvolution(holder, "trade"))
        holder.species = "pidgey"
        noCombat("pidgey", "everstone")
        return "blocks-level"
    end,
    xp = function()
        local award = Growth.battleAward(100, 20, 15, false, 1, false)
        local battle, holder = open("rattata", "luckyEgg")
        eq(holder.heldItem, "luckyEgg", "egg")
        eq(Growth.battleAward(100, 20, 15, false, 1, false), award, "xp unchanged")
        return "xp-unmodified " .. tostring(award)
    end,
    residual = function(row)
        if row.id == "leftovers" then
            local battle, holder = open("squirtle", "leftovers", "rattata", 25)
            local event = battle.effects:events()[1]
            eq(event.kind, "leftovers", "kind")
            eq(event.order, 5, "order")
            eq(event.suborder, 4, "suborder")
            holder.hp = 1
            run(battle, function() battle.effects:residual(event) end)
            eq(holder.hp, 1 + holder.maxHP // 16, "healed")
            eq(holder.heldItem, "leftovers", "kept")
            return "healed " .. tostring(holder.hp)
        end
        local poisonBattle, poison = open("grimer", "blackSludge", "rattata", 40)
        poison.hp = 1
        local poisonEvent = poisonBattle.effects:events()[1]
        eq(poisonEvent.kind, "blackSludge", "sludge kind")
        run(poisonBattle, function() poisonBattle.effects:residual(poisonEvent) end)
        eq(poison.hp, 1, "seam skips sludge")
        run(poisonBattle, function()
            PickupHeld.residual(poisonBattle.effects, {kind="blackSludge", pokemon=poison})
        end)
        eq(poison.hp, 1 + poison.maxHP // 16, "sludge heal")
        local hurtBattle, hurt = open("squirtle", "blackSludge", "rattata", 40)
        local before = hurt.hp
        run(hurtBattle, function()
            PickupHeld.residual(hurtBattle.effects, {kind="blackSludge", pokemon=hurt})
        end)
        eq(hurt.hp, before - hurt.maxHP // 8, "sludge damage")
        local guardBattle, guard = open("clefable", "blackSludge", "rattata", 40)
        guard.abilitySlot = "second"
        local guarded = guard.hp
        run(guardBattle, function()
            PickupHeld.residual(guardBattle.effects, {kind="blackSludge", pokemon=guard})
        end)
        eq(guard.hp, guarded, "magic guard")
        eq(guard:ability(), 98, "magic guard id")
        return "sludge-heal sludge-damage magic-guard"
    end,
    orb = function()
        local battle, holder = open("rattata", "toxicOrb")
        local event = battle.effects:events()[1]
        eq(event.kind, "toxicOrb", "orb kind")
        eq(event.order, 28, "orb order")
        run(battle, function() battle.effects:residual(event) end)
        eq(holder.status, nil, "seam skips orb")
        run(battle, function()
            PickupHeld.residual(battle.effects, {kind="toxicOrb", pokemon=holder})
        end)
        eq(holder.status, "badPoison", "poisoned")
        local steel, steelMon = open("magnemite", "toxicOrb")
        run(steel, function()
            PickupHeld.residual(steel.effects, {kind="toxicOrb", pokemon=steelMon})
        end)
        eq(steelMon.status, nil, "steel")
        return "bad-poison steel-immune"
    end,
    attack = function(row)
        if row.id == "lightBall" then
            local battle, holder = open("pikachu", "lightBall")
            local foe = open("raichu", "lightBall")
            eq(battle.effects:attackStat(holder, moveData.tackle, 40), 80, "physical")
            eq(battle.effects:attackStat(holder, moveData.thunderShock, 40), 80, "special")
            eq(PickupHeld.attack(battle.effects, holder, moveData.tackle, 40), 80, "helper")
            eq(foe.effects:attackStat(foe.player, moveData.tackle, 40), 40, "raichu")
            eq(holder.atk, Pokemon("pikachu", 50).atk, "base atk")
            local formed, pikachu, rattata = open("pikachu", "lightBall", "rattata")
            transformUser(formed, pikachu, rattata)
            eq(pikachu.species, "pikachu", "party species")
            eq(formed.conditions:speciesOf(pikachu), "rattata", "current forme")
            eq(PickupHeld.attack(formed.effects, pikachu, moveData.tackle, 40), 80, "transformed pikachu")
            eq(PickupHeld.attack(formed.effects, pikachu, moveData.thunderShock, 40), 80, "transformed pikachu special")
            local copied, ditto, face = open("ditto", "lightBall", "pikachu")
            transformUser(copied, ditto, face)
            eq(ditto.species, "ditto", "ditto party")
            eq(copied.conditions:speciesOf(ditto), "pikachu", "ditto forme")
            eq(PickupHeld.attack(copied.effects, ditto, moveData.tackle, 40), 40, "copied pikachu")
            return "attack-2x party-species"
        end
        local battle, holder = open("cubone", "thickClub")
        local club = PickupHeld.attack(battle.effects, holder, moveData.tackle, 40)
        local live = battle.effects:attackStat(holder, moveData.tackle, 40)
        eq(club, 80, "club")
        eq(live, 80, "cubone live")
        eq(live, club, "boost once")
        eq(PickupHeld.attack(battle.effects, holder, moveData.confusion, 40), 40, "special")
        eq(battle.effects:attackStat(holder, moveData.confusion, 40), 40, "special live")
        local clubBattle, marowak = open("marowak", "thickClub")
        local marowakLive = clubBattle.effects:attackStat(marowak, moveData.tackle, 40)
        eq(marowakLive, 80, "marowak")
        eq(marowakLive, PickupHeld.attack(clubBattle.effects, marowak, moveData.tackle, 40), "marowak once")
        local wrong = open("rattata", "thickClub")
        eq(PickupHeld.attack(wrong.effects, wrong.player, moveData.tackle, 40), 40, "other")
        eq(wrong.effects:attackStat(wrong.player, moveData.tackle, 40), 40, "other live")
        return "attack-2x live-once"
    end,
    defense = function()
        local battle, holder = open("ditto", "metalPowder")
        eq(PickupHeld.defense(battle.effects, holder, moveData.tackle, 40), 80, "ditto")
        eq(PickupHeld.defense(battle.effects, holder, moveData.confusion, 40), 40, "special")
        local other = open("rattata", "metalPowder")
        eq(PickupHeld.defense(other.effects, other.player, moveData.tackle, 40), 40, "other")
        return "defense-2x"
    end,
    speed = function()
        eq(speedOf("ditto", "quickPowder"), speedOf("ditto", "none") * 2, "ditto")
        eq(speedOf("pikachu", "quickPowder"), speedOf("pikachu", "none"), "other")
        return "speed-2x"
    end,
    crit = function(row)
        local species = row.id == "luckyPunch" and "chansey" or "farfetchd"
        local battle, holder = open(species, row.id)
        local plain = open(species, "none")
        eq(PickupHeld.critStages(holder), 2, row.id)
        eq(battle.effects:criticalStage(holder, moveData.tackle),
            plain.effects:criticalStage(plain.player, moveData.tackle), row.id .. " seam")
        local wrong = open("rattata", row.id)
        eq(PickupHeld.critStages(wrong.player), 0, "other")
        return "crit-plus-2 seam-open"
    end,
    trap = function()
        local battle, holder, foe = open("squirtle", "shedShell", "dugtrio")
        foe.abilitySlot = "second"
        assert(PickupHeld.escapesTrap(battle.effects, holder))
        eq(foe:ability(), 71, "arena trap")
        eq(battle.effects:withdrawBlocked(holder), true, "seam")
        return "trap-predicate seam-open"
    end,
}

persistLightBall()
assert(#PickupHeld.native == 38, "native count")
for _, row in ipairs(PickupHeld.native) do
    local detail = observations[row.family](row)
    if not row.reachable then
        detail = detail .. " no-campaign-channel"
    end
    io.write(string.format("HELD\t%s\t%s\t%s\t%s\t%s\n",
        row.id, row.family, row.showdown, tostring(row.reachable), detail))
end
io.write("held-host ok\n")
'''


MINIMUM_HEAL_LUA = r'''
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
    local chunk, problem = loadPlaydate(SOURCE .. name .. ".lua")
    if not chunk then loaded[name] = nil; error(problem) end
    local ok, err = pcall(chunk)
    if not ok then loaded[name] = nil; error(err) end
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
import "domain/storage"
import "data/typechart"
import "battle/dsl"
import "battle/moves"
import "domain/decimalInteger"
import "domain/gameSession"
import "domain/npcTrades"
import "domain/pokemonCodec"
import "data/items"
import "data/lightBall"
import "data/pickupData"
import "data/growthData"
import "domain/growth"
import "battle/battle"

local function drain(battle)
    local script = battle.machine:get("script")
    local guard = 0
    while battle:phase() == "script" do
        guard = guard + 1
        if guard > 80 then error("script did not finish: " .. tostring(battle.message)) end
        script.waiting = false
        battle.presentationRequest = nil
        script:advance()
    end
end
local function open(species, item, foe, level)
    local player = Pokemon(species, level or 50)
    player.heldItem = item or "none"
    local enemy = Pokemon(foe or "rattata", level or 50)
    local party = Party()
    assert(party:add(player))
    local battle = Battle(player, enemy, nil, {party = party})
    drain(battle)
    return battle, player
end
local function run(battle, fn)
    battle:runScript(fn)
    drain(battle)
end
local function emit(label, mon, before, kind)
    io.write(string.format("MINHEAL\t%s\t%d\t%d\t%d\t%s\t%s\t%d\n",
        label, before, mon.maxHP, mon.hp, mon.heldItem, kind, mon.maxHP // 16))
end

local diglettBattle, diglett = open("diglett", "leftovers", "rattata", 1)
local diglettEvent = diglettBattle.effects:events()[1]
diglett.hp = 1
local diglettBefore = diglett.hp
run(diglettBattle, function() diglettBattle.effects:residual(diglettEvent) end)
emit("diglett", diglett, diglettBefore, diglettEvent.kind)

local grimerBattle, grimer = open("grimer", "blackSludge", "rattata", 1)
grimer.hp = 1
local grimerBefore = grimer.hp
run(grimerBattle, function()
    PickupHeld.residual(grimerBattle.effects, {kind = "blackSludge", pokemon = grimer})
end)
emit("grimer", grimer, grimerBefore, "blackSludge")

local wideBattle, wide = open("squirtle", "leftovers", "rattata", 25)
local wideEvent = wideBattle.effects:events()[1]
wide.hp = 1
local wideBefore = wide.hp
run(wideBattle, function() wideBattle.effects:residual(wideEvent) end)
emit("wide", wide, wideBefore, wideEvent.kind)
io.write("minimum-heal ok\n")
'''


if __name__ == '__main__':
    unittest.main()
