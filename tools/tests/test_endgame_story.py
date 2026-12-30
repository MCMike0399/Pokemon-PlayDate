"""League story generated from pinned pokered, and the decisions that read it."""
from tools.tests import _env as host_env
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.generate_endgame_story import OUTPUT, build

ROOT = Path(__file__).resolve().parents[2]
POKERED = host_env.pokered_reference()


def lua_binary():
    for name in ('lua', 'lua5.4'):
        found = shutil.which(name)
        if found:
            return found
    raise AssertionError('Lua 5.4 is required')


LUA_RESERVED = {
    'and', 'break', 'do', 'else', 'elseif', 'end', 'false', 'for', 'function',
    'goto', 'if', 'in', 'local', 'nil', 'not', 'or', 'repeat', 'return', 'then',
    'true', 'until', 'while',
}


def lua_literal(value, level=0):
    if value is None:
        return 'nil'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        while True:
            marker = ']' + ('=' * level) + ']'
            if marker not in value:
                eq = '=' * level
                return f'[{eq}[{value}]{eq}]'
            level += 1
    if isinstance(value, list):
        return '{' + ','.join(lua_literal(item, level) for item in value) + '}'
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            if isinstance(key, str) and key.isidentifier() and key not in LUA_RESERVED:
                parts.append(f'{key}={lua_literal(item, level)}')
            else:
                quoted = json.dumps(key) if isinstance(key, str) else lua_literal(key, level)
                parts.append(f'[{quoted}]={lua_literal(item, level)}')
        return '{' + ','.join(parts) + '}'
    raise TypeError(type(value))


class EndgameStoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.generated = build(POKERED)
        cls.story = json.loads(cls.generated['story.json'])

    def test_generated_story_matches_the_pinned_sources(self):
        for name, raw in self.generated.items():
            self.assertEqual((OUTPUT / name).read_bytes(), raw, name)
        gym = self.story['viridian_gym']
        leader = gym['leader']
        self.assertEqual(gym['required_mask'], 127)
        self.assertEqual((gym['trigger']['x'], gym['trigger']['y']), (32, 8))
        self.assertEqual((gym['door']['x'], gym['door']['y']), (32, 7))
        self.assertEqual(len(gym['arrows']), 12)
        self.assertEqual(gym['arrows'][0], {'x': 19, 'y': 11, 'steps': [{'direction': 'up', 'count': 9}]})
        self.assertEqual((leader['x'], leader['y'], leader['roster'], leader['item']), (2, 1, 3, 'tm27'))
        self.assertEqual(leader['party'][-1], {'species': 'rhydon', 'level': 50})
        self.assertEqual(leader['id'], 'pokered:VIRIDIAN_GYM:objects:1')
        self.assertEqual([guard['badge'] for guard in self.story['route23']['guards']], [
            'BADGE_EARTH', 'BADGE_VOLCANO', 'BADGE_MARSH', 'BADGE_SOUL',
            'BADGE_RAINBOW', 'BADGE_THUNDER', 'BADGE_CASCADE'])
        session = (ROOT / 'Source/domain/gameSession.lua').read_text()
        for flag in ('BADGE_MARSH', 'BADGE_VOLCANO', 'BADGE_EARTH'):
            self.assertIn(flag, session)
        self.assertEqual([guard['y'] for guard in self.story['route23']['guards']],
                         [35, 56, 85, 96, 105, 119, 136])
        switches = {(row['map'], row['x'], row['y'], row['block']['x'], row['block']['y'])
                    for row in self.story['victory_road']['switches']}
        self.assertEqual(switches, {
            ('VictoryRoad1F', 17, 13, 4, 6),
            ('VictoryRoad2F', 1, 16, 3, 4),
            ('VictoryRoad2F', 9, 16, 11, 7),
            ('VictoryRoad3F', 3, 5, 3, 5),
        })
        rooms = self.story['elite_four']
        self.assertEqual([row['map'] for row in rooms],
                         ['LoreleisRoom', 'BrunosRoom', 'AgathasRoom', 'LancesRoom'])
        self.assertEqual([row['party'][-1]['species'] for row in rooms],
                         ['lapras', 'machamp', 'gengar', 'dragonite'])
        self.assertEqual([row['party'][-1]['level'] for row in rooms], [56, 58, 60, 62])
        parties = self.story['champion']['parties_by_player_starter']
        self.assertEqual(parties['charmander']['party'][-1]['species'], 'blastoise')
        self.assertEqual(parties['squirtle']['party'][-1]['species'], 'venusaur')
        self.assertEqual(parties['bulbasaur']['party'][-1]['species'], 'charizard')
        rival = self.story['route22_rival']['parties_by_player_starter']['charmander']['party'][-1]
        self.assertEqual(rival, {'species': 'blastoise', 'level': 53})
        opening = self.story['hall_of_fame']['credits'][0]
        self.assertEqual(opening['lines'], ['#MON', 'BLUE VERSION STAFF'])
        self.assertEqual(opening['mon'], 'venusaur')
        self.assertEqual(opening['command'], 'CRED_TEXT_FADE_MON')
        closing = self.story['hall_of_fame']['credits'][-1]
        self.assertTrue(closing['end'])
        self.assertEqual(closing['command'], 'CRED_THE_END')
        self.assertEqual(closing['graphic'], 'gfx/credits/the_end.2bpp')
        self.assertEqual(self.story['hall_of_fame']['return_to'], 'title')
        self.assertFalse(self.story['hall_of_fame']['saves'])
        self.assertEqual(self.story['hall_of_fame']['timing']['preamble_frames'], [100, 128])
        self.assertEqual(self.story['hall_of_fame']['timing']['scroll_tiles'], [7, 20])
        self.assertEqual(self.story['hall_of_fame']['oak_id'], 'pokered:HALL_OF_FAME:objects:1')
        gate = self.story['route22_gate']
        self.assertEqual(gate['y_split'], 4)
        self.assertEqual((gate['north_map'], gate['south_map'], gate['badge']),
                         ('ROUTE_23', 'ROUTE_22', 'BADGE_BOULDER'))

    def test_decisions_follow_the_story(self):
        module = ROOT / 'Source/game/endgameStory.lua'
        probe = r'''
json = { decodeFile = function(path)
    if string.find(path, "visual.json", 1, true) then return visual end
    return story
end }
dofile("tools/tests/playdate_import_stub.lua")
dofile(module_path)
local function check(actual, expected, label)
    if actual ~= expected then
        error(label .. " got " .. tostring(actual) .. " expected " .. tostring(expected))
    end
end
local bits = {}
for index, name in ipairs(EndgameStory.story().badge_bits) do bits[name] = true end
check(EndgameStory.badgeValue(bits), 255, "all badges")
bits.BADGE_EARTH = nil
check(EndgameStory.badgeValue(bits), 127, "seven badges")
check(EndgameStory.gymDoor(bits), "open-and-set", "gym opens")
bits.BADGE_VOLCANO = nil
check(EndgameStory.gymDoor(bits), "locked", "volcano still required")
bits.BADGE_VOLCANO = true
bits[EndgameStory.story().viridian_gym.open_event] = true
check(EndgameStory.gymDoor(bits), "open", "gym stays open")
local guard, accepted = EndgameStory.route23Guard(10, 35, {})
check(accepted, false, "earth gate denies")
check(guard.badge, "BADGE_EARTH", "earth gate")
local accepted_guard, has_badge = EndgameStory.route23Guard(10, 35, {BADGE_EARTH = true})
check(has_badge, true, "earth gate accepts")
check(accepted_guard.badge, "BADGE_EARTH", "accepted gate")
check(EndgameStory.route23Guard(14, 35, {}), nil, "earth gate is west of x 14")
local denied = EndgameStory.plan(guard.id, {flags = {}})
check(denied.status, "denied", "denied plan")
check(denied.steps[2].direction, "down", "denied step")
local switch = EndgameStory.boulderSwitch("VictoryRoad1F", 17, 13)
check(switch.event, "EVENT_VICTORY_ROAD_1_BOULDER_ON_SWITCH", "first switch")
check(EndgameStory.boulderSwitch("VictoryRoad3F", 23, 15).hide_toggle,
    "TOGGLE_VICTORY_ROAD_3F_BOULDER", "third floor hole")
check(EndgameStory.route22Party("charmander").party[#EndgameStory.route22Party("charmander").party].species,
    "blastoise", "route 22 ace")
check(EndgameStory.championParty("bulbasaur").party[#EndgameStory.championParty("bulbasaur").party].species,
    "charizard", "champion ace")
local arrow = EndgameStory.plan("pokered:VIRIDIAN_GYM:script:arrow", {arrow_x = 19, arrow_y = 11})
check(arrow.steps[1].count, 8, "arrow split")
check(arrow.steps[2].count, 1, "arrow remainder")
check(arrow.steps[1].direction, "up", "arrow direction")
local credits = EndgameStory.credits()
check(credits[1].lines[2], "BLUE VERSION STAFF", "credits")
check(credits[1].command, "CRED_TEXT_FADE_MON", "opening command")
check(credits[#credits].graphic, "gfx/credits/the_end.2bpp", "the end")
dofile(credits_path)
local player = CreditsPlayer.start(credits, EndgameStory.creditTiming())
local frames = 0
while not player.done do
    CreditsPlayer.advance(player)
    frames = frames + 1
    if frames > 20000 then error("credits did not finish") end
end
check(player.return_to, "title", "credits return")
check(frames, expected_frames, "credits length")
local hall = EndgameStory.plan(EndgameStory.story().hall_of_fame.oak_id, {flags = {}})
check(hall.return_to, "title", "hall returns")
check(hall.saves, true, "hall saves")
check(hall.blackout.zone_id, "pokered:PALLET_TOWN", "pallet blackout")
check(hall.changes.flags.EVENT_LANCES_ROOM_LOCK_DOOR, false, "indigo lock resets")
check(hall.steps[#hall.steps].op, "credits", "hall credits")
check(hall.changes.flags.TOGGLE_CERULEAN_CAVE_GUY, true, "cave guy hides")
local badges = 0
for name in pairs(hall.changes.flags) do
    if string.find(name, "BADGE_", 1, true) then badges = badges + 1 end
end
check(badges, 0, "no badge write")
print("endgame-decisions ok")
'''
        timing = self.story['hall_of_fame']['timing']
        fade = timing['fade_steps'] * timing['fade_hold']
        scroll = sum(timing['scroll_tiles'])
        holds = timing['hold']
        expected = sum(timing['preamble_frames'])
        for frame in self.story['hall_of_fame']['credits']:
            command = frame['command']
            if command == 'CRED_TEXT_FADE_MON':
                expected += fade + holds[command] + scroll
            elif command == 'CRED_TEXT_MON':
                expected += holds[command] + scroll
            elif command == 'CRED_TEXT_FADE':
                expected += fade + holds[command]
            elif command == 'CRED_TEXT':
                expected += holds[command]
            elif command == 'CRED_THE_END':
                # scripts/HallOfFame.asm waits 600 DelayFrames after FadeInCredits.
                # DelayFrame is one 60Hz vblank. 600 * 30 // 60 is 300 Playdate ticks.
                expected += holds[command] + fade + 600 * 30 // 60
            else:
                self.fail(command)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'probe.lua'
            visual = json.loads((ROOT / 'Source/data/endgame/visual.json').read_text())
            path.write_text('story = ' + lua_literal(self.story) + '\nvisual = '
                            + lua_literal(visual) + '\nmodule_path = '
                            + json.dumps(str(module)) + '\ncredits_path = '
                            + json.dumps(str(ROOT / 'Source/game/creditsPlayer.lua'))
                            + '\nexpected_frames = ' + str(expected) + '\n' + probe)
            completed = subprocess.run([lua_binary(), str(path)], check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('endgame-decisions ok', completed.stdout)

    def test_power_plant_before_the_hall(self):
        """A pre-Hall player can fight Zapdos and take Carbos without the postgame chunk.

        The A press is KantoWorld.tryInteract. The cry confirm is the callback
        the scene stores. FieldBattle.startSourceEncounter and
        SourceEncounters.prepare/terminal are the real functions. Save and
        reload is the quest-flag and item snapshot those owners publish.
        """
        probe = r'''
playdate = { file = { run = function() end }, graphics = {} }
local SOURCE = ROOT .. "/Source/"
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
        return math.tointeger(assert(tonumber(text:sub(start, i - 1)))) or tonumber(text:sub(start, i - 1))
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
local function integer(n, low, high)
    return type(n) == "number" and n % 1 == 0 and n >= low and n <= high
end
local function primitive(value, visited)
    local kind = type(value)
    if kind == "boolean" or kind == "string" then return value end
    if kind == "number" then return value end
    assert(kind == "table" and getmetatable(value) == nil, "primitive table required")
    visited = visited or {}
    assert(not visited[value], "cyclic data")
    visited[value] = true
    local out = {}
    for key, item in pairs(value) do
        out[key] = primitive(item, visited)
    end
    visited[value] = nil
    return out
end
local function array(value, limit)
    if type(value) ~= "table" or getmetatable(value) ~= nil or #value > limit then return false end
    local count = 0
    for key in pairs(value) do
        if not integer(key, 1, #value) then return false end
        count = count + 1
    end
    return count == #value
end
Party = {}
Party._integer, Party._primitive, Party._array = integer, primitive, array
function Party._validPokemon(mon)
    return type(mon) == "table" and type(mon.is) == "function" and mon:is("Pokemon")
        and pokemonData[mon.species] ~= nil and mon.maxHP == 1 and mon.hp == 1
end
pokemonData = setmetatable({}, {__index = function() return true end})
Inventory = { MONEY_LIMIT = 999999 }
GameSession = { _copy = primitive, activeRNGSession = function() return session end }
dofile(ROOT .. "/tools/tests/playdate_import_stub.lua")
import "game/sourceEvents"
import "data/items"
import "domain/sourceEncounters"
import "game/fieldBattle"
import "world/sourceActors"
import "game/kantoWorld"
import "game/endgameStory"

local cries = {}
KantoAudio = {}
function KantoAudio.playCry(species)
    cries[#cries + 1] = species
    return true
end
RulesRNG = {}
function RulesRNG.snapshot() return { seed = 1 } end
function RulesRNG.new()
    return { restore = function() end, snapshot = function() return { seed = 1 } end }
end
Specimen = {}
function Specimen.create(species, level, kind)
    assert(kind == "wild", "wild specimen")
    local enemy = { species = species, level = level, maxHP = 1, hp = 1 }
    function enemy:is(name) return name == "Pokemon" end
    function enemy:isAlive() return self.hp > 0 end
    return enemy
end
HideoutTowerController = { advance = function() return false end }

local lead = { species = "pikachu", maxHP = 1, hp = 1 }
function lead:is(name) return name == "Pokemon" end
function lead:isAlive() return self.hp > 0 end
local party = {
    firstUsable = function() return 1 end,
    active = function() return lead end,
    get = function() return lead end,
}
session = { _flags = {}, _items = {}, _pending = nil, _receipt = nil }
function session:questFlag(id) return self._flags[id] == true end
function session:flags() return { quest = self._flags } end
function session:party() return party end
function session:inventory() return { quantity = function() return 0 end } end
function session:getIntro() return { stage = "done" } end
function session:introStage() return "done" end
function session:fieldWorldEpoch() return 1 end
function session:prepareSourceEncounter(request, location)
    if self._pending then return nil, "source-encounter-already-active" end
    local ok, prepared = pcall(SourceEncounters.prepare, self, request, location)
    if not ok then return nil, tostring(prepared) end
    self._pending = prepared
    return prepared.token, prepared.enemy
end
function session:sourceEncounterToken(enemy)
    local prepared = self._pending
    return prepared and prepared.enemy == enemy and prepared.token or nil
end
function session:cancelSourceEncounter() self._pending = nil end
function session:takeSourceReceipt(id)
    local receipt = self._receipt
    if not receipt or receipt.id ~= id then return nil end
    self._receipt = nil
    return receipt
end
function session:transact(expected, changes)
    for id, value in pairs(expected.flags or {}) do
        if self:questFlag(id) ~= value then return false, "stale-flag" end
    end
    for id, quantity in pairs(expected.items or {}) do
        if self._items[id] ~= quantity then return false, "stale-item" end
    end
    for id, value in pairs(changes.flags or {}) do self._flags[id] = value end
    for _, step in ipairs(changes.items or {}) do
        assert(step.op == "add", "item grant")
        self._items[step.id] = (self._items[step.id] or 0) + step.quantity
    end
    return true
end

local ZAPDOS = "pokered:POWER_PLANT:objects:9"
local VOLTORB = "pokered:POWER_PLANT:objects:1"
local CARBOS = "pokered:POWER_PLANT:objects:10"
local PLANT = "pokered:POWER_PLANT"

local function shown(id)
    local meta = EndgameStory.actorMetadata(id)
    for _, condition in ipairs(meta.visibility or {}) do
        if (session:questFlag(condition.id) == true) ~= condition.equals then return false end
    end
    return true
end
local function snapshot()
    return primitive({ flags = session._flags, items = session._items })
end
local function reload(blob)
    session._flags = primitive(blob.flags)
    session._items = primitive(blob.items)
    session._pending = nil
    session._receipt = nil
end
local function clear_progress()
    session._flags = {}
    session._items = {}
    session._pending = nil
    session._receipt = nil
    lead.hp = 1
end

if ORDER == "harness" then
    dofile(SOURCE .. "game/postgameStory.lua")
    PostgameStory.ensureRuntime()
end
EndgameStory.install()
if ORDER ~= "harness" then
    assert(PostgameStory == nil, "postgame chunk loaded before the Hall")
end

local started = nil
local event = { epoch = 0, active = false }
currentName = "overworld"
function event:valid() return self.active end
function event:isTop() return currentName == "event" end
function event:source(labels, callback)
    self.openedLabel = labels[1]
    self.onConfirm = callback
end
function event:advance()
    HideoutTowerController.advance(self)
end
function event:fail(reason) error(reason, 0) end
function event:finish()
    self.active = false
    currentName = "overworld"
end
function event:enter(id)
    self.epoch = self.epoch + 1
    self.active = true
    self.id = id
    self.session = session
    self.game = game
    self.player = game.player
    self.openedLabel = nil
    self.onConfirm = nil
    self.endgameScene = nil
    self.postgameScene = nil
    local observation = {
        flags = session._flags, items = session._items, intro = "done", trainers = {},
        can_add = { carbos = true, hpUp = true, rareCandy = true, tm25 = true, tm33 = true },
        source_receipt = session:takeSourceReceipt(id),
    }
    self.plan = SourceEvents.plan(id, observation)
    if self.plan.scene == "endgame" or self.plan.scene == "postgame" then
        assert(HideoutTowerController.advance(self) == true, "scene did not take the talk")
    elseif self.plan.expected then
        local ok, reason = session:transact(self.plan.expected, self.plan.changes)
        assert(ok, reason)
        self.granted = true
    end
    self.status = self.plan.status
end
local machine = {}
function machine:getCurrent() return currentName end
function machine:depth() return 1 end
function machine:get(name)
    if name == "event" then return event end
    if name == "battle" then return {} end
    if name == "overworld" then
        return { sub = { getCurrent = function() return "explore" end } }
    end
end
function machine:push(name, id)
    assert(currentName == "overworld" and name == "event", "push")
    currentName = "event"
    event:enter(id)
end
function machine:change(name, requested, enemy)
    assert(name == "battle", "battle")
    assert(requested == lead, "lead")
    currentName = "battle"
    started = { species = enemy.species, level = enemy.level }
end
currentZone = {
    stableID = PLANT, width = 50, height = 40,
    isSliceReady = function() return false end,
}
PCTerminals = { tryInteract = function() return false end }
local actor = { gridX = 4, gridY = 9, def = {}, faceTowards = function() end }
local player = { gridX = 4, gridY = 10, facing = "up", isMoving = false }
function player:getFacingTile()
    if self.facing == "up" then return self.gridX, self.gridY - 1 end
    if self.facing == "down" then return self.gridX, self.gridY + 1 end
    if self.facing == "left" then return self.gridX - 1, self.gridY end
    return self.gridX + 1, self.gridY
end
local npcManager = { motion = { requestInteraction = function() return false end } }
function npcManager:getNPCAt(x, y)
    if x == actor.gridX and y == actor.gridY then return actor end
end
game = {
    player = player, session = session, machine = machine, npcManager = npcManager,
    getPlayerPokemon = function() return lead end,
}

local function reset_battle()
    currentName = "overworld"
    started = nil
    cries = {}
    event.epoch = 0
    event.active = false
    event.onConfirm = nil
    event.openedLabel = nil
    event.plan = nil
    event.endgameScene = nil
    event.postgameScene = nil
    event.granted = nil
    event.status = nil
    session._pending = nil
    lead.hp = 1
end
local function press_a(ax, ay, id, x, y, facing)
    reset_battle()
    currentZone.stableID = PLANT
    actor.gridX, actor.gridY = ax, ay
    actor.def.source_event_id = id
    player.gridX, player.gridY, player.facing = x, y, facing
    return KantoWorld.tryInteract(game)
end
local function confirm()
    assert(type(event.onConfirm) == "function", "cry text was not opened")
    event.onConfirm()
end
local function finish_battle(kind)
    local prepared = assert(session._pending, "no pending encounter")
    local enemy = prepared.enemy
    local won = kind == "victory"
    if kind == "victory" then enemy.hp = 0 end
    if kind == "defeat" then lead.hp = 0 end
    local battle = {
        session = session, party = party, player = lead, enemy = enemy,
        emittingEnd = true, endEmitted = true, outcome = kind,
    }
    function battle:hasUsablePlayer() return kind ~= "defeat" end
    if kind == "caught" then
        local result = {}
        prepared.capture = { caught = true, enemy = enemy, result = result }
        battle.caughtPokemon = enemy
        battle.captureResult = result
    end
    prepared.phase = "active"
    prepared.battle = battle
    prepared.fieldEpoch = session:fieldWorldEpoch()
    local terminal = SourceEncounters.terminal(session, prepared, battle, won, kind)
    for flag, value in pairs(terminal.flags) do session._flags[flag] = value end
    if kind ~= "defeat" and terminal.completed then
        session._receipt = { id = prepared.id, zone_id = prepared.zone_id, confirmed = true,
            kind = kind, completed = true }
    end
    session._pending = nil
    return terminal
end

local function zapdos_battle()
    clear_progress()
    local talked = press_a(4, 9, ZAPDOS, 4, 10, "up")
    assert(talked == true, "zapdos talk")
    if event.openedLabel ~= "_PowerPlantZapdosBattleText" then
        local block = player.lastTraversalBlock
        error("zapdos text got " .. tostring(event.openedLabel)
            .. " block " .. tostring(block and block.kind)
            .. " id " .. tostring(block and block.id)
            .. " where " .. tostring(currentName))
    end
    assert(#cries == 1 and cries[1] == "zapdos", "zapdos cry")
    confirm()
    assert(started.species == "zapdos" and started.level == 50, "zapdos level 50")
end

zapdos_battle()
if ORDER ~= "harness" then
    local words = EndgameStory.text("_PowerPlantZapdosBattleText")
    assert(words.recipe[1].text == "Gyaoo!@", "zapdos words")
    local buzz = EndgameStory.text("_PowerPlantVoltorbBattleText")
    assert(buzz.recipe[1].text == "Bzzzt!", "voltorb words")
    for _, kind in ipairs({ "victory", "caught", "run" }) do
        zapdos_battle()
        local terminal = finish_battle(kind)
        assert(terminal.completed == true, kind .. " completes")
        assert(session:questFlag("EVENT_BEAT_ZAPDOS") == true, kind .. " sets the flag")
        assert(shown(ZAPDOS) == false, kind .. " hides zapdos")
        local saved = snapshot()
        clear_progress()
        assert(session:questFlag("EVENT_BEAT_ZAPDOS") == false, "cleared")
        reload(saved)
        assert(session:questFlag("EVENT_BEAT_ZAPDOS") == true, kind .. " survives reload")
        assert(shown(ZAPDOS) == false, kind .. " stays hidden")
        assert(press_a(4, 9, ZAPDOS, 4, 10, "up") == true, "talk after " .. kind)
        assert(started == nil, kind .. " does not battle again")
    end
    zapdos_battle()
    local lost = finish_battle("defeat")
    assert(lost.completed == false, "loss does not complete")
    assert(session:questFlag("EVENT_BEAT_ZAPDOS") == false, "loss does not set the flag")
    assert(shown(ZAPDOS) == true, "loss leaves zapdos")
    local savedLoss = snapshot()
    clear_progress()
    reload(savedLoss)
    assert(session:questFlag("EVENT_BEAT_ZAPDOS") == false, "loss survives reload")
    assert(shown(ZAPDOS) == true, "zapdos remains after reload")

    clear_progress()
    assert(press_a(9, 20, VOLTORB, 9, 21, "up") == true, "voltorb talk")
    assert(event.openedLabel == "_PowerPlantVoltorbBattleText", "voltorb text")
    assert(#cries == 0, "disguised voltorb does not cry")
    confirm()
    assert(started.species == "voltorb" and started.level == 40, "voltorb level 40")

    clear_progress()
    assert(press_a(7, 25, CARBOS, 7, 26, "up") == true, "carbos talk")
    assert(event.granted == true, "carbos granted")
    assert(session._items.carbos == 1, "one carbos")
    assert(session:questFlag("PICKUP:" .. CARBOS) == true, "carbos flag")
    local savedItem = snapshot()
    clear_progress()
    reload(savedItem)
    assert(session._items.carbos == 1, "carbos survives reload")
    assert(session:questFlag("PICKUP:" .. CARBOS) == true, "carbos flag survives reload")
    assert(press_a(7, 25, CARBOS, 7, 26, "up") == true, "carbos again")
    assert(event.granted ~= true, "carbos is not granted twice")
    assert(session._items.carbos == 1, "carbos stays one")

    local ids = {}
    for index = 1, 14 do ids[index] = "pokered:POWER_PLANT:objects:" .. index end
    local handlers = {}
    local contents = {}
    for _, id in ipairs(ids) do
        assert(SourceEvents.has(id), "missing " .. id)
        handlers[id] = SourceEventHandlers[id]
        contents[id] = SourceEvents.descriptor(id).content
    end
    dofile(SOURCE .. "game/postgameStory.lua")
    PostgameStory.ensureRuntime()
    PostgameStory.ensureRuntime()
    for _, id in ipairs(ids) do
        assert(SourceEvents.has(id), "dropped " .. id)
        assert(SourceEvents.descriptor(id).content == contents[id], "reregistered " .. id)
        assert(SourceEventHandlers[id] == handlers[id], "handler replaced " .. id)
    end
    zapdos_battle()
    clear_progress()
    assert(press_a(9, 20, VOLTORB, 9, 21, "up") == true, "voltorb after postgame")
    confirm()
    assert(started.species == "voltorb" and started.level == 40, "voltorb still 40")
    clear_progress()
    assert(press_a(7, 25, CARBOS, 7, 26, "up") == true, "carbos after postgame")
    assert(session._items.carbos == 1, "carbos still once")
end
print("power-plant-" .. ORDER .. " ok")
'''
        def run(order):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'probe.lua'
                path.write_text('ROOT = ' + json.dumps(str(ROOT)) + '\nORDER = '
                                + json.dumps(order) + '\n' + probe)
                return subprocess.run([lua_binary(), str(path)], cwd=ROOT, check=False,
                                      capture_output=True, text=True)

        pre_hall = run('pre-hall')
        self.assertEqual(pre_hall.returncode, 0, pre_hall.stderr or pre_hall.stdout)
        self.assertIn('power-plant-pre-hall ok', pre_hall.stdout)
        harness = run('harness')
        self.assertEqual(harness.returncode, 0, harness.stderr or harness.stdout)
        self.assertIn('power-plant-harness ok', harness.stdout)


if __name__ == '__main__':
    unittest.main()
