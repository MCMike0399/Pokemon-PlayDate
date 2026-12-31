-- Read-only, JSON-safe semantic state. Never retain sprites or callbacks.
HarnessDiagnostics = {}

-- entries keeps one return and cancel keeps a second across the final call.
-- Three slots are filled on the first call so a later call does not allocate.
local SLOT_COUNT <const> = 3
local activePool = nil
local owned = setmetatable({}, {__mode = "k"})
local function T()
    if not activePool then return {} end
    local reused = activePool[#activePool]
    if reused then
        activePool[#activePool] = nil
        return reused
    end
    local created = {}
    owned[created] = true
    return created
end
local function closedPhase()
    local value = T()
    value.phase = "closed"
    return value
end
local function orClosed(value)
    if value then return value end
    return closedPhase()
end

local STAT_NAMES <const> = {"atk", "def", "spa", "spd", "spe", "acc", "eva"}

local function shownVitals(battle, mon)
    local level, hp, maxHP = battle:presentationVitals(mon)
    local vitals = T()
    vitals.level, vitals.hp, vitals.maxHP = level, hp, maxHP
    return vitals
end

local function pokemon(mon)
    if not mon then
        local absent = T()
        absent.present = false
        return absent
    end
    local pp, maxPP, moves, stages = T(), T(), T(), T()
    for i, key in ipairs(mon.moves or {}) do
        moves[i] = key
        maxPP[key] = moveData[key].maxPP
    end
    for key, value in pairs(mon.pp or {}) do pp[key] = value end
    for _, stat in ipairs(STAT_NAMES) do stages[stat] = mon.statStages[stat] end
    local actual = T()
    actual.maxHP, actual.atk, actual.def = mon.maxHP, mon.atk, mon.def
    actual.spa, actual.spd, actual.spe = mon.spa, mon.spd, mon.spe
    local types = T()
    types[1], types[2] = mon.type, mon.type2
    local result = T()
    result.present = true
    result.species = mon.species
    result.level = mon.level
    result.nature_id = mon.natureId
    result.ability_slot = mon.abilitySlot
    result.ability_id = mon:ability()
    result.held_item = mon.heldItem
    result.sex = mon:getSex()
    result.sex_provenance = mon:attributes().sexProvenance
    result.individuals = mon:individuals()
    result.canonical_stats = mon:calculatedStats()
    result.actual_stats = actual
    result.hp = mon.hp
    result.maxHP = mon.maxHP
    result.xp = mon.xp
    result.status = mon.status or "none"
    result.types = types
    result.statusTurns = mon.statusTurns
    result.sleepDuration = mon.sleepDuration or 0
    result.confusion = mon.confusion or 0
    result.flinched = mon.flinched or false
    result.pp = pp
    result.maxPP = maxPP
    result.moves = moves
    result.stat_stages = stages
    result.pending_evolution = mon.pendingEvolution ~= nil
    result.pending_evolution_level = mon.pendingEvolution and mon.pendingEvolution.level or 0
    result.pending_moves = #mon:getPendingMoveChoices()
    result.pending_choices = mon:getPendingMoveChoices()
    return result
end
local function moveInfo(key, index, mon, enemy, effects, battle)
    local move = assert(moveData[key], "unknown observed move")
    local result = T()
    result.key = key
    result.index = index
    result.type = move.type
    result.category = move.category
    result.power = move.power
    result.accuracy = move.accuracy
    result.priority = move.priority
    result.pp = mon and mon.pp[key] or nil
    result.power_rule = move.powerRule
    result.damage_rule = move.damageRule
    result.attempt_rule = move.attemptRule
    result.charge_rule = move.chargeRule
    result.lock_rule = move.lockRule
    if mon and enemy then
        local offense, defense = move.category == "special" and "spa" or "atk", move.category == "special" and "spd" or "def"
        result.attack = applyStageMod(mon[offense], mon.statStages[offense])
        result.defense = applyStageMod(enemy[defense], enemy.statStages[defense])
        if effects then
            result.attack = effects:attackStat(mon, move, result.attack)
            result.defense = effects:defenseStat(enemy, move, result.defense)
        end
        if move.category == "physical" and mon.status == "burn" and not (effects and effects:ignoresBurn(mon)) then
            result.attack = result.attack / 2
        end
        local threshold, mode = accuracyThreshold(move, mon, enemy, effects)
        result.effective_accuracy = threshold
        result.accuracy_mode = mode or (move.accuracy == 0 and "always" or "ordinary")
        result.ohko = move.ohko == true
        if battle then
            result.effective_power = battle:effectiveMovePower(move, mon, enemy)
            local fixed = effects:fixedDamage(move, mon, enemy)
            if fixed then result.fixed_damage = math.max(0, fixed) end
            if result.effective_power > 0 and move.category ~= "status" then result.crit_stage = effects:criticalStage(mon, move) end
        end
        local sameType
        if battle then
            result.effectiveness = move.typeless and 1 or battle:typeMatchup(move.type, enemy)
            sameType = battle:hasType(mon, move.type)
        else
            result.effectiveness = move.typeless and 1 or TypeChart.getMatchup(move.type, enemy.type, enemy.type2)
            sameType = mon.type == move.type or mon.type2 == move.type
        end
        result.stab = not move.typeless and sameType and 1.5 or 1
    end
    return result
end
local function legalMoves(battle)
    local result = T()
    for _, choice in ipairs(battle:availableMoves(battle.player)) do
        result[#result + 1] = moveInfo(choice.key, choice.index, battle.player, battle.enemy, battle.effects, battle)
    end
    return result
end
local function learningSnapshot(state)
    if not state then return closedPhase() end
    local incoming = state:getSnapshot()
    local result = T()
    for key, value in pairs(incoming) do result[key] = value end
    if state.active and state.pokemon then
        if state.pendingMove then result.move_info = moveInfo(state.pendingMove) end
        local known = T()
        for index, moveKey in ipairs(state.pokemon.moves) do
            local info <const> = moveInfo(moveKey, index, state.pokemon)
            info.protected_hm = Teaching.protectedMove(moveKey)
            known[index] = info
        end
        result.known_moves = known
    end
    return result
end
local function menu(value)
    if not value then return nil end
    local result = T()
    result.active = value.isActive
    result.selected = value.selectedIndex
    result.options = value.options
    result.columns = value.columns
    return result
end
local function ui(state)
    if not state then return closedPhase() end
    local result = T()
    result.phase = state.phase or "closed"
    result.selected = state.selected or (state.menu and state.menu.selectedIndex)
    result.menu = menu(state.menu)
    result.lastSave = state.lastSave
    result.message = state.message
    result.lastResult = state.lastResult
    return result
end

local remembered = setmetatable({}, {__mode = "k"})
function HarnessDiagnostics.releaseRetainedViews()
    for key in pairs(remembered) do remembered[key] = nil end
end
local stampPending, stampPP, stampStages, stampFields, stampParts = {}, {}, {}, {}, {}
local function clearList(list)
    for index = #list, 1, -1 do list[index] = nil end
end
local function pendingStamp(mon)
    clearList(stampPending)
    for _, choice in ipairs(mon.pendingMoveChoices or {}) do
        stampPending[#stampPending + 1] = tostring(choice.id) .. ":" .. tostring(choice.move) .. ":" .. tostring(choice.level)
    end
    return table.concat(stampPending, ",")
end
local function partyStamp(members, active)
    clearList(stampParts)
    for index, mon in ipairs(members) do
        clearList(stampPP)
        for _, key in ipairs(mon.moves or {}) do
            stampPP[#stampPP + 1] = key .. ":" .. tostring(mon.pp and mon.pp[key])
        end
        clearList(stampStages)
        for _, stat in ipairs(STAT_NAMES) do
            stampStages[#stampStages + 1] = tostring(mon.statStages and mon.statStages[stat])
        end
        clearList(stampFields)
        stampFields[1] = tostring(mon.hp)
        stampFields[2] = tostring(mon.maxHP)
        stampFields[3] = tostring(mon.xp)
        stampFields[4] = tostring(mon.level)
        stampFields[5] = mon.status or ""
        stampFields[6] = tostring(mon.statusTurns)
        stampFields[7] = tostring(mon.sleepDuration or 0)
        stampFields[8] = tostring(mon.confusion or 0)
        stampFields[9] = tostring(mon.flinched or false)
        stampFields[10] = mon.heldItem or ""
        stampFields[11] = tostring(mon.pendingEvolution ~= nil)
        stampFields[12] = pendingStamp(mon)
        stampFields[13] = table.concat(stampPP, ",")
        stampFields[14] = table.concat(stampStages, ",")
        stampParts[index] = table.concat(stampFields, "/")
    end
    stampParts[#stampParts + 1] = "active:" .. tostring(active)
    return table.concat(stampParts, ";")
end
local function leadView(game, party)
    local lead = game:getPlayerPokemon()
    if not lead then
        local absent = T()
        absent.present = false
        return absent
    end
    local members = game.session:party():members()
    for index, mon in ipairs(members) do
        if mon == lead and party.members[index] then return party.members[index] end
    end
    return pokemon(lead)
end
local function reusedViews(game)
    local session = game.session
    local flagGeneration, quest, trainers, dexGeneration, dex = session:diagnosticToken()
    local slots, money = session:inventory():diagnosticToken()
    local members = session:party():members()
    local active = session:party():activeIndex()
    local stamp = partyStamp(members, active)
    local prior = remembered[session]
    if prior and prior.flagGeneration == flagGeneration and prior.quest == quest
        and prior.trainers == trainers and prior.dexGeneration == dexGeneration and prior.dex == dex
        and prior.slots == slots and prior.money == money and prior.stamp == stamp then
        return prior.party, prior.inventory, prior.flags, prior.pokedex
    end
    local party = {count = #members, active = active, members = {}}
    for index, mon in ipairs(members) do party.members[index] = pokemon(mon) end
    local inventory = {slots = session:inventory():slots(), money = money, quantities = {}}
    for id in pairs(ItemData.definitions) do inventory.quantities[id] = session:inventory():quantity(id) end
    local flags = session:flags()
    local pokedex = session:pokedex()
    remembered[session] = {flagGeneration = flagGeneration, quest = quest, trainers = trainers,
        dexGeneration = dexGeneration, dex = dex, slots = slots, money = money, stamp = stamp,
        party = party, inventory = inventory, flags = flags, pokedex = pokedex}
    return party, inventory, flags, pokedex
end

local function fillBattle(battle, battleState)
    if not battle then
        local absent = T()
        absent.present = false
        return absent
    end
    local view = T()
    local presentation = T()
    presentation.player = shownVitals(battle, battle.player)
    presentation.enemy = shownVitals(battle, battle.enemy)
    presentation.xp_gauge = "authoritative-model"
    view.presentation = presentation
    view.rewards = battle:getRewardSnapshot()
    view.phase = battle:phase()
    view.message = battle.message
    view.lastDamage = battle.lastDamage
    view.conditions = battle:getConditionsSnapshot()
    view.effects = battle.effects:snapshot()
    view.force_switch = battle:getForceSwitchSnapshot()
    view.move_gaps = battle:getMoveGaps()
    local abilities = T()
    abilities.player = battle.effects:effectiveAbility(battle.player)
    abilities.enemy = battle.effects:effectiveAbility(battle.enemy)
    view.effective_abilities = abilities
    view.learning = battle:getLearningSnapshot()
    view.forced_switch = battle:needsForcedSwitch()
    view.selection_kind = battle.selectionKind or "none"
    local capture = battle.captureResult
    if not capture then
        capture = T()
        capture.caught = false
        capture.checks = 0
    end
    view.capture_result = capture
    view.capture_animation = battleState.scene:getCaptureSnapshot()
    view.attackerSide = battle.attackerSide
    view.trainerName = battle.trainerName
    view.outcome = battle.outcome or "ongoing"
    view.current_move = battle.currentMoveKey or "none"
    view.available_player_moves = #battle:availableMoves(battle.player)
    view.legal_moves = legalMoves(battle)
    view.needs_struggle = battle:needsStruggle()
    view.introPhase = battleState.scene.introPhase
    view.introTimer = battleState.scene.introTimer
    view.introDrawing = battleState.scene.introDrawing
    view.irisRadius = battleState.scene.irisRadius
    view.flashTimer = battle.flashTimer
    view.isFlashing = battle.isFlashing
    view.flashHide = battleState.scene.flashHide
    view.shakeTimer = battle.shakeTimer
    view.shakeIntensity = battle.shakeIntensity
    view.shakeX = battleState.scene.shakeX or 0
    view.shakeY = battleState.scene.shakeY or 0
    view.inMoveSelect = battleState.scene.inMoveSelect
    view.enemy = pokemon(battle.enemy)
    view.player = pokemon(battle.player)
    view.waiting = battle.machine:current().waiting
    view.runAttempts = battle.runAttempts
    view.shift_choice = battle.shiftChoice ~= nil
    view.menu = menu(battleState.scene.mainMenu)
    view.moveMenu = menu(battleState.scene.moveMenu)
    return view
end

local function buildSnapshot(game)
    local root = game.machine
    local top = root:current()
    local world = root:get("overworld")
    local battleState = root:get("battle")
    local battle = battleState.battle
    local player = game.player
    local dialogState = root:get("dialog")
    local dialog = dialogState.dialog
    local tile = player and currentZone.tiles[player.gridY + 1]
    local npcs = T()
    for _, npc in ipairs(game.npcManager.npcs) do
        local row = T()
        row.name = npc.name
        row.x = npc.gridX
        row.y = npc.gridY
        row.source_event_id = npc.def and npc.def.source_event_id
        row.pixel_x = npc.x
        row.pixel_y = npc.y
        row.facing = npc.facing
        row.interacted = npc.hasInteracted and npc:hasInteracted() or npc.interacted
        row.motion = game.npcManager.motion:actor(npc)
        npcs[#npcs + 1] = row
    end
    local savedPool = activePool
    activePool = nil
    local party, inventory, sessionFlags, sessionDex = reusedViews(game)
    activePool = savedPool
    local snap = T()
    snap.display = HarnessCapture.display()
    local fieldEncounter = game.lastEncounterSession == game.session and game.lastEncounterAttempt or nil
    if not fieldEncounter then
        fieldEncounter = T()
        fieldEncounter.kind = "none"
        fieldEncounter.reason = "not-attempted"
    end
    snap.field_encounter = fieldEncounter
    local performance = T()
    performance.heap_kib = collectgarbage("count")
    performance.elapsed_ms = playdate.getCurrentTimeMilliseconds()
    snap.performance = performance
    local motion = T()
    motion.rng = game.session:worldRngData()
    motion.live = game.npcManager.motion:snapshot()
    motion.captured = game.session:actorData()
    motion.paused = root:getCurrent() ~= "overworld" or root:depth() ~= 1 or world.sub:getCurrent() ~= "explore"
    snap.world_motion = motion
    snap.item_pc = orClosed(root:get("itemPC") and root:get("itemPC"):getSnapshot())
    snap.home_rest = orClosed(root:get("homeRest") and root:get("homeRest"):getSnapshot())
    snap.town_map = orClosed(root:get("townMap") and root:get("townMap"):getSnapshot())
    local fieldItem = game.lastFieldItem
    if not fieldItem then
        fieldItem = T()
        fieldItem.kind = "none"
    end
    snap.field_item = fieldItem
    snap.pc = root:get("pc"):getSnapshot()
    snap.evolution = root:get("evolution"):getSnapshot()
    local frame = T()
    frame.tick = HarnessCapture.tick
    frame.phase = HarnessCapture.phase
    snap.frame = frame
    snap.root = root:getCurrent()
    snap.stack = root:stackNames()
    snap.overworld = world.sub:getCurrent()
    snap.zone = getCurrentZoneKey()
    snap.zone_id = currentZone and currentZone.stableID
    local sessionView = T()
    sessionView.item_storage = game.session:itemStorage():toData()
    sessionView.party = party
    sessionView.inventory = inventory
    sessionView.flags = sessionFlags
    sessionView.checkpoint = game.session:checkpoint()
    sessionView.pokedex = sessionDex
    snap.session = sessionView
    snap.party = party
    snap.inventory = inventory
    snap.pause = ui(root:get("pause"))
    snap.title = ui(root:get("title"))
    snap.title_metadata = root:get("title") and root:get("title").metadata or nil
    snap.field_move = ui(root:get("fieldMove"))
    snap.party_ui = ui(root:get("party"))
    snap.bag = ui(root:get("bag"))
    snap.party_info = root:get("party"):getInfoSnapshot()
    snap.bag_held = root:get("bag"):getHeldSnapshot()
    snap.shop = orClosed(root:get("shop") and root:get("shop"):getSnapshot())
    snap.event = orClosed(root:get("event") and root:get("event"):getSnapshot())
    snap.pokedex = orClosed(root:get("pokedex") and root:get("pokedex"):getSnapshot())
    local story = T()
    story.stage = Story.get(game).stage
    story.starter = Story.get(game).starter or "none"
    story.rivalStarter = Story.get(game).rivalStarter or "none"
    story.rivalOutcome = Story.get(game).rivalOutcome
    snap.story = story
    local playerView
    if not player then
        playerView = T()
        playerView.present = false
    else
        playerView = T()
        playerView.x = player.gridX
        playerView.y = player.gridY
        playerView.pixelX = player.x
        playerView.pixelY = player.y
        playerView.facing = player.facing
        playerView.moving = player.isMoving
        playerView.settled = not player.isMoving
        playerView.isJumping = player.isJumping
        playerView.jumpOffset = player.jumpOffset
        playerView.moveFrames = player.moveFrames
        playerView.groundPixelX = player.groundPixelX
        playerView.groundPixelY = player.groundPixelY
        playerView.lastTraversalBlock = player.lastTraversalBlock
        playerView.pendingEdgeDoor = player.pendingEdgeDoor ~= nil
        playerView.tile = tile and tile[player.gridX + 1]
    end
    snap.player = playerView
    snap.pokemon = leadView(game, party)
    snap.battle = fillBattle(battle, battleState)
    local dialogView = T()
    dialogView.active = root:is("dialog") and dialog.isActive
    dialogView.line = dialog.currentLine
    dialogView.instance = dialogState.generation
    dialogView.ready = root:is("dialog") and dialog.isActive and dialog.charIndex >= #(dialog.lines[dialog.currentLine] or "")
    snap.dialog = dialogView
    local camera = T()
    camera.x = game.camera.x
    camera.y = game.camera.y
    snap.camera = camera
    snap.npcs = npcs
    snap.sprites = playdate.graphics.sprite.spriteCount()
    snap.learning = learningSnapshot(root:get("learning"))
    local outcome = game.lastBattleOutcome
    local outcomeView = T()
    if outcome then
        outcomeView.trainer_id = outcome.trainer_id
        outcomeView.kind = outcome.kind
        outcomeView.won = outcome.won
        outcomeView.blackout = outcome.blackout
        outcomeView.player_hp = outcome.player_hp
        outcomeView.enemy_hp = outcome.enemy_hp
        outcomeView.payout = outcome.payout or 0
        outcomeView.money_delta = outcome.money_delta or 0
    else
        outcomeView.kind = "none"
    end
    snap.last_battle_outcome = outcomeView
    local flagView = T()
    flagView.noEncounters = DEBUG_FLAGS.noEncounters
    flagView.showGrid = DEBUG_FLAGS.showGrid
    flagView.showFPS = DEBUG_FLAGS.showFPS
    snap.flags = flagView
    local rng = RulesRNG and RulesRNG.snapshot() or nil
    if not rng then rng = T() end
    snap.rng = rng
    snap.transitions = game:recentTransitions()
    return snap, top
end

local snapshotSlots = {}
for slotIndex = 1, SLOT_COUNT do snapshotSlots[slotIndex] = {root = nil, pool = {}} end
local snapshotSlotIndex = 1
local snapshotWarmed = false

local function reclaimSlot(slot)
    local pool = {}
    local seen = {}
    local function walk(value)
        if type(value) ~= "table" or seen[value] or not owned[value] then return end
        seen[value] = true
        for key, child in pairs(value) do
            walk(key)
            walk(child)
        end
        pool[#pool + 1] = value
        for key in pairs(value) do value[key] = nil end
    end
    walk(slot.root)
    slot.pool = pool
    slot.root = nil
end

local function cloneOwned(value, seen)
    if type(value) ~= "table" then return value end
    local found = seen[value]
    if found ~= nil then return found end
    if not owned[value] then
        seen[value] = value
        return value
    end
    local copy = {}
    owned[copy] = true
    seen[value] = copy
    for key, child in pairs(value) do
        copy[cloneOwned(key, seen)] = cloneOwned(child, seen)
    end
    return copy
end

function HarnessDiagnostics.snapshot(game)
    if not snapshotWarmed then
        snapshotWarmed = true
        activePool = snapshotSlots[1].pool
        local ok, root = pcall(buildSnapshot, game)
        activePool = nil
        if not ok then error(root, 0) end
        snapshotSlots[1].root = root
        for index = 2, SLOT_COUNT do
            snapshotSlots[index].root = cloneOwned(root, {})
        end
        snapshotSlotIndex = 2
        return root
    end
    local slot = snapshotSlots[snapshotSlotIndex]
    snapshotSlotIndex = snapshotSlotIndex % SLOT_COUNT + 1
    reclaimSlot(slot)
    activePool = slot.pool
    local ok, root = pcall(buildSnapshot, game)
    activePool = nil
    if not ok then error(root, 0) end
    slot.root = root
    return root
end

function HarnessDiagnostics.lookup(snapshot, path)
    local value = snapshot
    for key in path:gmatch("[^.]+") do
        if type(value) ~= "table" then return nil end
        value = value[tonumber(key) or key]
    end
    return value
end

-- Heavy observations are request-only. No snapshot/trace calls this code.
-- Cache only a real successful disk Save/Continue, tied to its session identity.
local boundaries = setmetatable({}, {__mode="k"})
local function equal(a, b)
    if type(a) ~= type(b) then
        return false
    end
    if type(a) ~= "table" then
        return a == b
    end
    for key, value in pairs(a) do
        if not equal(value, b[key]) then
            return false
        end
    end
    for key in pairs(b) do
        if a[key] == nil then
            return false
        end
    end
    return true
end
local function armBoundary(game)
    if game.saves.observeBoundary then return end
    game.saves.observeBoundary = function(session, kind, payload, metadata)
        -- SaveStore supplies a detached primitive record. Nothing here calls
        -- captureSession/captureTraversal or samples current moving actors.
        boundaries[game.saves] = {session=session, kind=kind, payload=payload,
            sequence=metadata.sequence, slot=metadata.slot, reason=metadata.reason}
    end
end
local function actorMap(list)
    if type(list) ~= "table" or not Party._array(list, 64) then return end
    local index = {}
    for _, actor in ipairs(list) do
        if type(actor) ~= "table" or getmetatable(actor) ~= nil
            or type(actor.id) ~= "string" or index[actor.id] then return end
        index[actor.id] = actor
    end
    return index
end
-- A corrected source visibility rule can leave a saved actor list
-- non-canonical. Accept exactly that migration, report it, and require every
-- surviving actor and every other field to re-encode byte-identically.
-- Unknown or added ids, changed survivors or a removal that the current source
-- descriptor and flags do not prove hidden still fail the canonical roundtrip.
local function actorVisibilityMigration(payload, encoded)
    local rawMotion = payload.worldMotion
    local canonicalMotion = encoded.worldMotion
    if type(rawMotion) ~= "table" or type(canonicalMotion) ~= "table" then return end
    local raw, canonical = rawMotion.actors, canonicalMotion.actors
    if type(raw) ~= "table" or type(canonical) ~= "table" then return end
    local saved, kept = actorMap(raw.actors), actorMap(canonical.actors)
    if not saved or not kept then return end
    if raw.count ~= #raw.actors or canonical.count ~= #canonical.actors then return end
    for id, actor in pairs(kept) do
        if not equal(saved[id], actor) then return end
    end
    local dropped = {}
    for id in pairs(saved) do
        if kept[id] == nil then dropped[#dropped + 1] = id end
    end
    if #dropped == 0 then return end
    local before, after = GameSession._copy(payload), GameSession._copy(encoded)
    before.worldMotion.actors.count, after.worldMotion.actors.count = "actor-count", "actor-count"
    before.worldMotion.actors.actors, after.worldMotion.actors.actors = "actor-list", "actor-list"
    if not equal(before, after) then return end
    -- Prove the removals against the saved candidate world/location/flags,
    -- not live caller state or the validator's own report.
    local flags = {quest = payload.questFlags, trainers = payload.trainerFlags}
    local ok, proof = pcall(SourceActors.hidden, dropped, payload.world, payload.location, flags)
    if not ok or type(proof) ~= "table" then return end
    for _, id in ipairs(dropped) do
        if proof[id] ~= true then return end
    end
    table.sort(dropped)
    return {reason = "source-actor-visibility", dropped = dropped}
end
local function canonicalSession(session)
    return assert(SessionCodec.encode(session,
        {root="overworld", overworld="explore", settled=true}))
end
local function codecObservation(game, payload, trustedBoundary)
    local deps = game:getSessionDependencies()
    local encoded
    if trustedBoundary then
        -- A literal Save/Continue already matches the installed session, so
        -- the common path does not decode the selected slot again. Any other
        -- payload is canonicalized from those bytes. Later play must not
        -- become the receipt.
        encoded = canonicalSession(game.session)
        if not equal(payload, encoded) then
            local valid, problem = SessionCodec.validate(payload, deps)
            assert(valid, problem)
            encoded = canonicalSession(assert(SessionCodec.decode(payload, deps)))
        end
    else
        local valid, problem = SessionCodec.validate(payload, deps)
        assert(valid, problem)
        encoded = canonicalSession(assert(SessionCodec.decode(payload, deps)))
    end
    local literal = equal(payload, encoded)
    local migration
    if not literal then
        migration = actorVisibilityMigration(payload, encoded)
        assert(migration, "noncanonical session boundary roundtrip")
    end
    -- Keep the raw selected-slot payload and sequence distinct from the
    -- canonical re-encode. roundtrip_equal is literal equality only.
    return {version=SessionCodec.VERSION, valid=true, roundtrip_equal=literal,
        migrated_equal=literal or migration ~= nil, migration=migration,
        payload=payload, canonical=encoded}
end
-- Narrow development seams. The native contract suite proves these exact
-- predicates without manufacturing a live Save/Continue boundary.
HarnessDiagnostics._actorVisibilityMigration = actorVisibilityMigration
HarnessDiagnostics._codecObservation = codecObservation
local function observeOwners(game)
    local export = assert(json.decodeFile("dev/ceruleanJourney.json"), "missing owner projection")
    assert(export.schema == 1 and export.session_codec == SessionCodec.VERSION, "stale owner projection")
    local actual = SourceEvents.trainerDefinitions()
    local expected = GameSession._copy(export.trainers)
    for id, variants in pairs(export.rivals) do
        local registered = assert(actual[id], "unregistered rival: " .. id)
        local selected = {}
        for starter, definition in pairs(variants) do
            selected[starter] = {party=definition.party, payout=definition.payout}
            local base = GameSession._copy(registered)
            base.party, base.payout, base.rival_parties = definition.party, definition.payout, nil
            assert(equal(base, definition), "rival definition drift: " .. id)
        end
        assert(equal(registered.rival_parties, selected), "unregistered rival variants")
        expected[id] = registered
    end
    for id, definition in pairs(expected) do
        assert(equal(actual[id], definition), "registered trainer definition differs: " .. id)
    end
    for _, id in ipairs(export.events) do
        assert(SourceEvents.has(id), "unregistered projected event: " .. id)
    end
    for id, shop in pairs(export.shops) do
        local descriptor = assert(SourceEvents.descriptor(id))
        assert(descriptor.kind == "program" and #descriptor.steps == 1
            and descriptor.steps[1].op == "shop", "shop dispatch differs")
        assert(equal(ItemData.marts[descriptor.steps[1].id], shop.stock), "shop stock differs")
        for item, price in pairs(shop.prices) do
            assert(ItemData.definitions[item].price == price, "shop price differs")
        end
    end
    assert(equal(CeruleanStory.pcPlayer(), export.bill_pc_player), "Bill PC player binding differs")
    armBoundary(game)
    return {kind="owners", valid=true, version=SessionCodec.VERSION}
end
function HarnessDiagnostics.observe(game, kind)
    local ownerMap = kind:match("^midgame%-owners:([%w_]+)$")
    if kind == "midgame-owners" or ownerMap then
        local registered, shops, compatibility, trainers = {}, {}, {}, {}
        local manifestHash = SourceMaps._sharedCompact().manifest_sha256
        for _, name in ipairs(ownerMap and {ownerMap} or {}) do
            local entry = SourceMaps.entry(name)
            local record = SourceMaps.record("data/sourceMapCache/runtime-" .. name .. ".json")
            local definition = record.definition
            assert(record.manifest_sha256 == manifestHash and record.source_sha256 == entry.source_sha256
                and definition.name == name and definition.id == entry.id,
                "owner observation runtime metadata differs")
            local events = {}
            for _, group in ipairs({"objects", "background_events"}) do
                for _, event in ipairs(definition.events[group]) do events[#events + 1] = event end
            end
            for _, event in ipairs(events) do
                registered[event.id] = SourceEvents.has(event.id)
                trainers[event.id] = SourceEvents.trainerDefinition(event.id)
                local descriptor = SourceEvents.descriptor(event.id)
                local step = descriptor and descriptor.kind == "program" and descriptor.steps[1]
                if step and step.op == "shop" then
                    local stock = assert(ItemData.marts[step.id])
                    local prices = {}
                    for _, item in ipairs(stock) do prices[item] = ItemData.definitions[item].price end
                    shops[event.id] = {stock=GameSession._copy(stock), prices=prices}
                end
            end
        end
        for _, hm in ipairs({"hm01", "hm02", "hm03", "hm04", "hm05"}) do
            compatibility[hm] = {}
            for species, moves in pairs(MachineData.compatibility) do
                if moves[hm] then table.insert(compatibility[hm], species) end
            end
            table.sort(compatibility[hm])
        end
        armBoundary(game)
        return {kind=kind, valid=true, version=SessionCodec.VERSION,
            registered_events=registered, shops=shops, hm_compatibility=compatibility,
            trainers=trainers, map_name=ownerMap}
    end
    if kind == "midgame-state" then
        local event = game.machine:get("event")
        local slotView = event and event.celadonSlotView
        local gear = game.machine:get("fieldGear")
        local gearView = {installed = gear ~= nil, active = gear and gear.active == true or false,
            phase = gear and gear.phase or "unregistered", frame = gear and gear.frame or 0,
            kind = gear and gear.plan and gear.plan.kind or "none",
            response = gear and gear.response or 0,
            result = game.lastFieldGear and GameSession._copy(game.lastFieldGear) or nil}
        return {kind=kind, zone_id=currentZone and currentZone.stableID,
            coins=game.session:coins(), celadonSlotView=slotView and GameSession._copy(slotView) or nil,
            fieldWorld=game.session:fieldWorldData(), fieldTravel=game.session:fieldTravelData(),
            fieldRuntime=game.getFieldTravelSnapshot and game:getFieldTravelSnapshot() or {installed=false},
            fieldUI=ui(game.machine:get("fieldTravel")), fieldGear=gearView,
            safari=SafariRuntime and SafariRuntime.observe(game) or {sessionInstalled=false}}
    end
    if kind == "purity" then
        -- Prepared real-SDK witness: repeated requests must preserve the entire
        -- canonical session, live world/actors, identities and both RNG owners.
        local session, storage, party = game.session, game.session:storage(), game.session:party()
        local gate = {root="overworld", overworld="explore", settled=true}
        local before = assert(SessionCodec.encode(session, gate))
        local actors = game.npcManager.motion:snapshot()
        local world, rng = WorldDeltas.export(), RulesRNG.snapshot()
        HarnessDiagnostics.observe(game, "validate")
        HarnessDiagnostics.observe(game, "validate")
        assert(game.session == session and session:storage() == storage and session:party() == party,
            "observation changed owner identity")
        assert(equal(before, assert(SessionCodec.encode(session, gate))), "observation changed session")
        assert(equal(actors, game.npcManager.motion:snapshot()), "observation changed live actors")
        assert(equal(world, WorldDeltas.export()), "observation changed live world")
        assert(equal(rng, RulesRNG.snapshot()), "observation consumed rules RNG")
        return {kind="purity", valid=true, version=SessionCodec.VERSION}
    end
    if kind == "vermilion-owners" then
        local export = assert(json.decodeFile("dev/vermilionJourney.json"))
        assert(export.schema == 1 and export.session_codec == SessionCodec.VERSION, "stale Vermilion projection")
        local actual = SourceEvents.trainerDefinitions()
        for id, definition in pairs(export.trainers) do
            assert(equal(actual[id], definition), "Vermilion trainer differs: " .. id)
        end
        for id in pairs(export.events) do
            assert(SourceEvents.has(id), "unregistered Vermilion event: " .. id)
        end
        assert(SourceEvents.has("pokered:DAYCARE:objects:1"), "Day Care service not registered")
        armBoundary(game)
        return {kind=kind, valid=true, version=SessionCodec.VERSION}
    end
    if kind == "vermilion-collection" then
        local session = game.session
        return {kind=kind,owned=session:pokedex().owned,
            party=assert(session:party():toData(PokemonCodec.encode)),
            storage=assert(session:storage():toData(PokemonCodec.encode))}
    end
    if kind == "vermilion-encounter-terrain" then
        local zone, cells = assert(currentZone), {}
        for y=0,zone.height-1 do
            for x=0,zone.width-1 do
                local policy = zone:encounterPolicyAt(x,y)
                if policy and policy.rate.value > 0 then cells[#cells+1]={x=x,y=y} end
            end
        end
        return {kind=kind,zone_id=zone.stableID,cells=cells}
    end
    if kind == "vermilion-aide-fixture" then
        local result = GameSession._copy(assert(game.lastVermilionAideFixture,
            "missing explicit supplementary Vermilion aide fixture"))
        result.kind = kind
        return result
    end
    if kind == "vermilion-daycare" then
        local owner = Daycare.observe(game.session)
        local quote = owner.pokemon and Daycare.plan(owner, "withdraw") or nil
        return {kind=kind,owner=owner,withdrawal=quote}
    end
    if kind == "vermilion-world" then
        local zone = assert(currentZone)
        local cells = {}
        local export = assert(json.decodeFile("dev/vermilionJourney.json"))
        if zone.stableID == "pokered:VERMILION_CITY" then
            local padding = export.maps.VermilionCity.padding
            for _, site in ipairs(export.cut_sites) do
                for _, cell in ipairs(site.cells) do
                    local x, y = cell.x+padding, cell.y
                    cells[#cells+1] = {x=x,y=y,key=zone.registry:key(zone.tiles[y+1][x+1])}
                end
            end
        end
        return {kind=kind,zone_id=zone.stableID,cells=cells,collision=GameSession._copy(zone.collision)}
    end
    if kind == "owners" then return observeOwners(game) end
    armBoundary(game)
    if kind == "validate" then
        -- Validation of existing session data only: no traversal capture/repair.
        local world = game.machine:get("overworld")
        assert(game.machine:getCurrent() == "overworld" and game.machine:depth() == 1
            and world.sub:getCurrent() == "explore" and game.player and not game.player.isMoving
            and not game.player.pendingEdgeDoor and not game.player.pendingConnection,
            "read-only validation requires settled exploration")
        local payload = assert(SessionCodec.encode(game.session,
            {root="overworld", overworld="explore", settled=true}))
        local result = codecObservation(game, payload)
        -- Fresh validation is deliberately not a Save/Continue receipt and
        -- must already be canonical: no loaded selected-slot migration here.
        assert(result.roundtrip_equal, "fresh session validation is not canonical")
        result.payload, result.canonical, result.kind = nil, nil, "validate"
        return result
    end
    assert(kind == "saved" or kind == "loaded", "unknown observation")
    local boundary = assert(boundaries[game.saves], "no observed Save/Continue boundary")
    assert(boundary.session == game.session and boundary.kind == kind,
        "stale or wrong Save/Continue boundary")
    local result = codecObservation(game, boundary.payload, true)
    result.kind, result.sequence, result.slot = kind, boundary.sequence, boundary.slot
    return result
end
