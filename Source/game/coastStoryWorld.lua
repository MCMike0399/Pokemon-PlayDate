-- Live calls into CoastStory. Map bodies stay Lane A's manifest.
import "game/coastStory"
import "ui/menu"

local gfx <const> = playdate.graphics

CoastStoryWorld = {}

local STEP <const> = { up = { 0, -1 }, down = { 0, 1 }, left = { -1, 0 }, right = { 1, 0 } }
local OPEN <const> = 0x0e

local enteredMap
local buttons
local forcedWarp
local arrival

local function quest(session)
    return session:flags().quest
end

local function setCollision(zone, x, y, solid)
    if y < 0 or x < 0 or not zone.collision or not zone.collision[y + 1] or zone.collision[y + 1][x + 1] == nil then
        return
    end
    local row = {}
    for index = 1, #zone.collision[y + 1] do
        row[index] = zone.collision[y + 1][index]
    end
    row[x + 1] = solid and 1 or 0
    zone.collision[y + 1] = row
end

local function setBlock(zone, block, padding)
    for dy = 0, 1 do
        for dx = 0, 1 do
            setCollision(zone, block.x * 2 + dx + padding, block.y * 2 + dy,
                CoastStory.gateQuadrantSolid(block.block, dx, dy))
        end
    end
end

local function applyBlocks(game, map)
    local zone <const> = currentZone
    if not zone then
        return
    end
    local name <const> = SourceMaps.nameForID(map)
    local entry <const> = name and SourceMaps.entry(name)
    local padding <const> = entry and entry.padding or 0
    local flags <const> = quest(game.session)
    if map == "pokered:CINNABAR_GYM" then
        for _, block in ipairs(CoastStory.gymGates(flags)) do
            setBlock(zone, block, padding)
        end
    end
    local doors = CoastStory.mansionDoors(map, flags.EVENT_MANSION_SWITCH_ON == true)
    if doors then
        for _, block in ipairs(doors) do
            setBlock(zone, block, padding)
        end
    end
end

local function boulderShown(session, id)
    local rules = CoastStory.boulderVisibility(id)
    if not rules then
        return true
    end
    for _, rule in ipairs(rules) do
        if (session:questFlag(rule.id) == true) ~= rule.equals then
            return false
        end
    end
    return true
end

-- HideObject for a boulder that just fell. The floor below appears on its
-- own map enter, from the same flag, the way ShowObject does.
local function concealFallen(game)
    local pending = {}
    for _, npc in ipairs(game.npcManager.npcs) do
        local id = npc.def and npc.def.source_event_id
        if id and not boulderShown(game.session, id) then
            pending[#pending + 1] = npc
        end
    end
    for _, npc in ipairs(pending) do
        game.npcManager:removeNPC(npc)
    end
end

local function fall(game, map, x, y)
    local hole = CoastStory.boulderFall(map, x, y)
    if not hole or game.session:questFlag(hole.flag) then
        return false
    end
    game.session:setQuestFlag(hole.flag, true)
    return true
end

local function holes(game, player, map)
    local hole = CoastStory.playerHole(map, player.gridX, player.gridY, false)
    if not hole then
        return false
    end
    local entry = SourceMaps.entry(hole.entry)
    if not entry then
        return false
    end
    arrival = { map = hole.map, x = hole.x, y = hole.y }
    player.pendingEdgeDoor = {
        to = entry.key,
        toX = hole.x,
        toY = hole.y,
        facing = "down",
    }
    return true
end

local function current(game, player, map)
    local landed = arrival and arrival.map == map and arrival.x == player.gridX and arrival.y == player.gridY
    if landed then
        arrival = nil
    end
    local row = CoastStory.current(map, player.gridX, player.gridY, quest(game.session), landed)
    if not row or not row.buttons or #row.buttons == 0 then
        return false
    end
    buttons = row.buttons
    -- BIT_FORCED_WARP on the Seafoam currents. A surf step never takes a
    -- door by itself, so the last button has to hand the landing warp to
    -- pendingEdgeDoor, which explore already honors.
    forcedWarp = row.forced_warp == true
    return true
end

-- Bottom-row cavern warps are stored with edge = "down", so getDoorAt
-- skips the tile the stairs current lands on. sourceBindings.lua sets
-- that edge when the warp is on the last row of an interior map.
local function doorAt(x, y)
    if not currentZone or not currentZone.doors then
        return nil
    end
    for _, door in ipairs(currentZone.doors) do
        if door.x == x and door.y == y then
            return door
        end
    end
    return nil
end

local function advance(player)
    local step = table.remove(buttons, 1)
    if not step or not STEP[step] then
        buttons = nil
        forcedWarp = false
        return false
    end
    local delta <const> = STEP[step]
    local last <const> = #buttons == 0
    player:tryMove(delta[1], delta[2])
    if last and forcedWarp and player.isMoving then
        local door = doorAt(player.gridX + delta[1], player.gridY + delta[2])
        if door then
            player.pendingEdgeDoor = door
        end
    end
    if last then
        buttons = nil
        forcedWarp = false
    end
    if not player.isMoving and not player.pendingEdgeDoor then
        buttons = nil
        forcedWarp = false
        return false
    end
    return true
end

local function gymDoor(game, player, map)
    if map ~= "pokered:CINNABAR_ISLAND" then
        return false
    end
    local locked = CoastStory.gymDoor(player.gridX, player.gridY, game.session:inventory():quantity("secretKey") > 0)
    if not locked then
        return false
    end
    player.facing = locked.facing
    player:updateSprite()
    game.machine:push("dialog", locked.text, function()
        if game.player and not game.player.isMoving then
            game.player:tryMove(0, 1)
        end
    end)
    return true
end

local connectionWrapped = false
local DIRECTION_STEP <const> = { up = { 0, -1 }, down = { 0, 1 }, left = { -1, 0 }, right = { 1, 0 } }

local function nameForKey(key)
    for _, name in ipairs(SourceMaps.names()) do
        if SourceMaps.entry(name).key == key then
            return name
        end
    end
end

-- KantoWorld and PewterWorld refuse a collision-1 origin, and location
-- resolution refuses a collision-1 arrival. Route 19's west bank is water
-- on both sides (foot $14). Allow that one case while surfing. Land edges
-- and every walking step still use the original connection.
local function surfConnection(game, zone, x, y, direction)
    local step = DIRECTION_STEP[direction]
    if not step or not game or not game.session or not zone then
        return nil
    end
    local travel = game.session:fieldTravelData()
    if not travel or travel.mode ~= "surfing" then
        return nil
    end
    local nextX, nextY = x + step[1], y + step[2]
    if nextX >= 0 and nextY >= 0 and nextX < zone.width and nextY < zone.height then
        return nil
    end
    local name = SourceMaps.nameForID(zone.stableID)
    if not name then
        return nil
    end
    local link = SourceMaps.connection(name, x, y, direction)
    if not link then
        return nil
    end
    local target = nameForKey(link.to)
    if not target then
        return nil
    end
    local origin = SourceMaps.cell(name, x, y).terrain
    local arrival = SourceMaps.cell(target, link.x, link.y).terrain
    local originSet = SourceMaps.descriptor(name).tileset.constant
    local arrivalSet = SourceMaps.descriptor(target).tileset.constant
    if not CoastStory.surfEdge(true, origin, arrival, true) then
        return nil
    end
    if not FieldTravel.surfSurface(origin, originSet) or not FieldTravel.surfSurface(arrival, arrivalSet) then
        return nil
    end
    return {
        to = link.to, toX = link.x, toY = link.y, facing = link.facing,
        connection = true, source = link.source,
    }
end

local function allowSurfConnections()
    if connectionWrapped or not KantoWorld or not KantoWorld.connection then
        return
    end
    local original = KantoWorld.connection
    function KantoWorld.connection(game, zone, x, y, direction)
        local door = surfConnection(game, zone, x, y, direction)
        if door then
            return door
        end
        return original(game, zone, x, y, direction)
    end
    connectionWrapped = true
end

local quizMenu

local function ensureQuiz(game)
    if game.machine:get("coastQuiz") then
        return
    end
    quizMenu = BattleMenu()
    game.machine:register("coastQuiz", {
        enter = function(self, quiz)
            self.quiz = quiz
            local lines = CoastStory.quizLines(quiz.index)
            self.question = lines and lines.question or ""
            quizMenu:show({ "YES", "NO" }, function(index)
                local choice = index == 1 and "yes" or "no"
                local result = CoastStory.quizAnswer(quiz.index, choice)
                self.machine:pop()
                if not result then
                    return
                end
                local spoken = CoastStory.quizLines(quiz.index)
                if result.correct then
                    if not quiz.game.session:questFlag(result.flag) then
                        quiz.game.session:setQuestFlag(result.flag, true)
                    end
                    applyBlocks(quiz.game, "pokered:CINNABAR_GYM")
                    quiz.game.machine:push("dialog", spoken.correct)
                    return
                end
                quiz.game.machine:push("dialog", spoken.incorrect, function()
                    local id = "pokered:CINNABAR_GYM:objects:" .. tostring(result.opponent)
                    if SourceEvents and SourceEvents.has(id) then
                        quiz.game.machine:push("event", id, { mode = "talk" })
                    end
                end)
            end, function()
                quizMenu.onSelect(2, "NO")
            end)
        end,
        handleInput = function()
            quizMenu:handleInput()
        end,
        draw = function(self)
            local quiz = self.quiz
            local camera = quiz and quiz.game and quiz.game.camera
            if camera then
                camera:reset()
            end
            gfx.setDrawOffset(0, 0)
            gfx.setColor(gfx.kColorWhite)
            gfx.fillRect(8, 156, 384, 76)
            gfx.setColor(gfx.kColorBlack)
            gfx.drawRect(8, 156, 384, 76)
            gfx.drawTextInRect(self.question or "", 16, 164, 210, 60)
            quizMenu:draw(236, 164, 144, 60)
            if camera then
                camera:apply()
            end
        end,
        exit = function(self)
            self.quiz = nil
            quizMenu:hide()
        end,
        update = function() end,
    })
end

-- The question tile is the hidden event. The player stands south of it,
-- facing up, and presses A. That is PrintCinnabarQuiz's facing check.
local function quizInteract(game)
    if currentZone.stableID ~= "pokered:CINNABAR_GYM" or not game.player or game.player.facing ~= "up" then
        return false
    end
    local x, y = game.player:getFacingTile()
    local quiz = CoastStory.quizAt(x, y)
    if not quiz then
        return false
    end
    local opened = CoastStory.quizAnswer(quiz.index, quiz.answer)
    if opened and game.session:questFlag(opened.flag) then
        return false
    end
    local lines = CoastStory.quizLines(quiz.index)
    if not lines then
        return false
    end
    ensureQuiz(game)
    game.machine:push("dialog", lines.intro, function()
        game.machine:push("coastQuiz", { index = quiz.index, game = game })
    end)
    return true
end

local switchMenu

local function ensureSwitch(game)
    if game.machine:get("coastSwitch") then
        return
    end
    switchMenu = BattleMenu()
    game.machine:register("coastSwitch", {
        enter = function(self, switch)
            self.switch = switch
            local lines = CoastStory.switchLines()
            switchMenu:show({ "YES", "NO" }, function(index)
                local yes = index == 1
                local on = switch.game.session:questFlag("EVENT_MANSION_SWITCH_ON") == true
                local decision = CoastStory.switchDecision(on, yes)
                self.machine:pop()
                if decision.changed then
                    switch.game.session:setQuestFlag("EVENT_MANSION_SWITCH_ON", decision.on)
                    applyBlocks(switch.game, currentZone.stableID)
                end
                switch.game.machine:push("dialog", yes and lines.pressed or lines.declined)
            end, function()
                switchMenu.onSelect(2, "NO")
            end)
        end,
        handleInput = function()
            switchMenu:handleInput()
        end,
        draw = function(self)
            local switch = self.switch
            local camera = switch and switch.game and switch.game.camera
            if camera then
                camera:reset()
            end
            gfx.setDrawOffset(0, 0)
            gfx.setColor(gfx.kColorWhite)
            gfx.fillRect(8, 156, 384, 76)
            gfx.setColor(gfx.kColorBlack)
            gfx.drawRect(8, 156, 384, 76)
            gfx.drawTextInRect("Press it?", 16, 164, 210, 60)
            switchMenu:draw(236, 164, 144, 60)
            if camera then
                camera:apply()
            end
        end,
        exit = function(self)
            self.switch = nil
            switchMenu:hide()
        end,
        update = function() end,
    })
end

-- hidden_events.asm. The statue is the facing tile. YesNoChoice item 0
-- toggles EVENT_MANSION_SWITCH_ON, and the map script replaces the gates.
local function switchInteract(game)
    if not game.player or game.player.facing ~= "up" then
        return false
    end
    local x, y = game.player:getFacingTile()
    if not CoastStory.mansionSwitch(currentZone.stableID, x, y) then
        return false
    end
    local lines = CoastStory.switchLines()
    ensureSwitch(game)
    game.machine:push("dialog", lines.prompt, function()
        game.machine:push("coastSwitch", { game = game })
    end)
    return true
end

local described = false
local ARTICUNO <const> = "pokered:SEAFOAM_ISLANDS_B4F:objects:3"
local articunoInstalled = false
local gymInstalled = false
local coastPackageInstalled = false

function CoastStoryWorld.advanceArticuno(state)
    if not state.plan or state.plan.scene ~= "coast-articuno" then
        return false
    end
    if not state:valid() or not state:isTop() then
        return true
    end
    if not state.coastArticuno or state.coastArticuno.epoch ~= state.epoch then
        state.coastArticuno = { epoch = state.epoch, phase = "text" }
        if state.plan.scene_script == "return" then
            if KantoScenes and KantoScenes.reconcileActors then
                KantoScenes.reconcileActors(state.game)
            end
            state:finish()
            return true
        end
        state:source({ "_SeafoamIslandsB4FArticunoBattleText" }, function()
            state:advance()
        end)
        return true
    end
    if state.coastArticuno.phase == "text" and state.plan.scene_script == "battle" then
        state.coastArticuno.phase = "battle"
        local request <const> = CoastStory.articunoRequest(state.session:flags().quest)
        local ok, reason = FieldBattle.startSourceEncounter(state.game, request)
        if not ok then
            state:fail(reason)
        end
    end
    return true
end

local function decorateActors(descriptor)
    if not descriptor or not descriptor.actors then
        return descriptor
    end
    for _, spec in ipairs(descriptor.actors) do
        local rules = CoastStory.boulderVisibility(spec.id)
        if rules then
            for _, rule in ipairs(rules) do
                spec.visibility[#spec.visibility + 1] = {
                    group = rule.group, id = rule.id, equals = rule.equals,
                }
            end
        end
        if spec.id == "pokered:SEAFOAM_ISLANDS_B4F:objects:3" then
            spec.visibility[#spec.visibility + 1] = {
                group = "quest", id = "EVENT_BEAT_ARTICUNO", equals = false,
            }
        end
    end
    return descriptor
end

function CoastStoryWorld.install()
    allowSurfConnections()
    if not articunoInstalled then
        local build <const> = SourceActors.objectDefinition
        function SourceActors.objectDefinition(definition, event, spec, options)
            local actor = build(definition, event, spec, options)
            if event.id == ARTICUNO and options and options.questFlag then
                local prior = actor.appearsIf
                actor.appearsIf = function()
                    if prior and not prior() then
                        return false
                    end
                    return options.questFlag("EVENT_BEAT_ARTICUNO") ~= true
                end
            end
            return actor
        end
        SourceEventHandlers[ARTICUNO] = function(observation)
            return CoastStory.articunoPlan(observation)
        end
        SourceEvents.registerEventSource("coastArticuno", {
            [ARTICUNO] = { kind = "bespoke", content = "coastArticuno" },
        })
        SourceEvents.registerTextSource("coastArticuno", CoastStory.articunoText)
        local previous <const> = HideoutTowerController.advance
        function HideoutTowerController.advance(state)
            if CoastStoryWorld.advanceArticuno(state) then
                return true
            end
            return previous(state)
        end
        articunoInstalled = true
    end
    if not gymInstalled then
        SourceEvents.registerEventSource("coastGym", CoastStory.gymEvents())
        SourceEvents.registerTextSource("coastGym", CoastStory.articunoText)
        SourceEvents.registerTrainerSource("coastGym", CoastStory.gymTrainers)
        gymInstalled = true
    end
    if not coastPackageInstalled then
        -- The nurse and the two Mansion medicines stay on coastGym. events.json
        -- still has those rows because the coast script check reads them, and
        -- the cache generator can only drop whole maps. Skip the three ids here.
        local register <const> = SourceEvents._registerContent
        function SourceEvents._registerContent(name, index, fields, trainers, contentOverride, overrides)
            if name == "zCoast" then
                local events = {}
                for id, digest in pairs(index.records.events.events) do
                    if id ~= "pokered:CINNABAR_POKECENTER:objects:1"
                        and id ~= "pokered:POKEMON_MANSION_3F:objects:3"
                        and id ~= "pokered:POKEMON_MANSION_B1F:objects:4" then
                        events[id] = digest
                    end
                end
                index = {
                    records = { events = { events = events, signs = index.records.events.signs } },
                    contents = index.contents,
                    items = index.items,
                    trainer_flags = index.trainer_flags,
                }
            end
            return register(name, index, fields, trainers, contentOverride, overrides)
        end
        CeruleanContent.registerPackage("zCoast", "data/zCoast/")
        SourceEvents._registerContent = register
        coastPackageInstalled = true
    end
    if not described then
        local describe = SourceActors.describe
        function SourceActors.describe(...)
            return decorateActors(describe(...))
        end
        described = true
    end
    SourceEvents.registerWorldHooks("pokered:ROUTE_19:script:coast", {
        beforeSpawn = function(game)
            local zone = currentZone
            if not zone or not zone.npcDefs then
                return false
            end
            for _, def in ipairs(zone.npcDefs) do
                local id = def.source_event_id
                local rules = id and CoastStory.boulderVisibility(id)
                if rules and not def.coastBoulder then
                    local prior = def.appearsIf
                    def.appearsIf = function()
                        if prior and not prior() then
                            return false
                        end
                        return boulderShown(game.session, id)
                    end
                    def.coastBoulder = true
                end
            end
            return false
        end,
        onLeave = function()
            enteredMap = nil
            buttons = nil
            forcedWarp = false
            return false
        end,
        onEnter = function(game)
            local map <const> = currentZone.stableID
            if enteredMap == map then
                return false
            end
            enteredMap = map
            buttons = nil
            forcedWarp = false
            local plan = CoastStory.scriptFlags(map)
            if plan then
                for id in pairs(plan.set or {}) do
                    if not game.session:questFlag(id) then
                        game.session:setQuestFlag(id, true)
                    end
                end
                for id in pairs(plan.clear or {}) do
                    if game.session:questFlag(id) then
                        game.session:setQuestFlag(id, false)
                    end
                end
            end
            applyBlocks(game, map)
            return false
        end,
        explore = function(game)
            local player <const> = game.player
            local map <const> = currentZone.stableID
            if buttons then
                return advance(player)
            end
            local travel = game.lastFieldTravel
            if travel and travel.key == "strength" and travel.kind == "pushed" then
                local fell = false
                for _, npc in ipairs(game.npcManager.npcs) do
                    if npc.def and npc.def.source_boulder and fall(game, map, npc.gridX, npc.gridY) then
                        fell = true
                    end
                end
                if fell then
                    concealFallen(game)
                end
                game.lastFieldTravel = nil
            end
            if holes(game, player, map) then
                return true
            end
            if current(game, player, map) then
                return advance(player)
            end
            return gymDoor(game, player, map)
        end,
        interact = function(game)
            if quizInteract(game) then
                return true
            end
            if switchInteract(game) then
                return true
            end
            local key = CoastStory.secretKey()
            if currentZone.stableID ~= key.map then
                return false
            end
            local player <const> = game.player
            local x, y = player:getFacingTile()
            if x ~= key.x or y ~= key.y or game.session:questFlag(key.flag) then
                return false
            end
            local quantity = game.session:inventory():quantity(key.item)
            local ok = game.session:transact(
                { flags = { [key.flag] = false }, items = { [key.item] = quantity } },
                { flags = { [key.flag] = true }, items = { { op = "add", id = key.item, quantity = 1 } } }
            )
            game.machine:push("dialog", ok and { "Found the", "SECRET KEY!" } or { "The bag is full." })
            return true
        end,
    })
end
