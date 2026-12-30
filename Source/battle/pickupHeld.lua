-- Pinned Showdown Gen V item callbacks, using the existing battle/HP owners.
-- No suppression or item-consumption producers are introduced here.
-- Battle.lua and effects.lua already call speed, matchup, event, and residual.
-- Attack, defense, power, crit, order, escape, and trap modifiers are ready
-- for the owners of those seams. This file does not call them itself.
PickupHeld = {}

local typePower <const> = {
    silverPowder = "bug", metalCoat = "steel", softSand = "ground",
    sharpBeak = "flying", poisonBarb = "poison", twistedSpoon = "psychic",
}

-- The 38 rows in docs/validation/coverage-evidence/held-native-index.json.
-- reachable follows the mechanics inventory. wired means a live battle call
-- already applies the effect. showdown is the pinned items.ts key, or "".
PickupHeld.native = {
    {id = "moonStone", family = "none", reachable = true, wired = true, showdown = "moonstone"},
    {id = "tinyMushroom", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "bigMushroom", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "pearl", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "bigPearl", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "stardust", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "starPiece", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "rawstBerry", family = "berry", reachable = false, wired = false, showdown = "rawstberry"},
    {id = "aspearBerry", family = "berry", reachable = false, wired = false, showdown = "aspearberry"},
    {id = "leppaBerry", family = "berry", reachable = false, wired = false, showdown = "leppaberry"},
    {id = "lumBerry", family = "berry", reachable = false, wired = false, showdown = "lumberry"},
    {id = "shucaBerry", family = "resist", reachable = false, wired = false, showdown = "shucaberry"},
    {id = "payapaBerry", family = "resist", reachable = false, wired = false, showdown = "payapaberry"},
    {id = "quickClaw", family = "order", reachable = false, wired = false, showdown = "quickclaw"},
    {id = "kingsRock", family = "flinch", reachable = true, wired = true, showdown = "kingsrock"},
    {id = "silverPowder", family = "power", reachable = false, wired = false, showdown = "silverpowder"},
    {id = "smokeBall", family = "escape", reachable = false, wired = false, showdown = ""},
    {id = "everstone", family = "evolution", reachable = false, wired = false, showdown = ""},
    {id = "luckyEgg", family = "xp", reachable = false, wired = false, showdown = ""},
    {id = "metalCoat", family = "power", reachable = false, wired = false, showdown = "metalcoat"},
    {id = "leftovers", family = "residual", reachable = true, wired = true, showdown = "leftovers"},
    {id = "dragonScale", family = "none", reachable = false, wired = true, showdown = "dragonscale"},
    {id = "lightBall", family = "attack", reachable = true, wired = true, showdown = "lightball"},
    {id = "softSand", family = "power", reachable = false, wired = false, showdown = "softsand"},
    {id = "sharpBeak", family = "power", reachable = false, wired = false, showdown = "sharpbeak"},
    {id = "poisonBarb", family = "power", reachable = false, wired = false, showdown = "poisonbarb"},
    {id = "twistedSpoon", family = "power", reachable = false, wired = false, showdown = "twistedspoon"},
    {id = "luckyPunch", family = "crit", reachable = false, wired = false, showdown = "luckypunch"},
    {id = "metalPowder", family = "defense", reachable = false, wired = false, showdown = "metalpowder"},
    {id = "thickClub", family = "attack", reachable = false, wired = false, showdown = "thickclub"},
    {id = "stick", family = "crit", reachable = false, wired = false, showdown = "stick"},
    {id = "toxicOrb", family = "orb", reachable = false, wired = false, showdown = "toxicorb"},
    {id = "quickPowder", family = "speed", reachable = false, wired = true, showdown = "quickpowder"},
    {id = "laggingTail", family = "order", reachable = false, wired = false, showdown = "laggingtail"},
    {id = "blackSludge", family = "residual", reachable = false, wired = false, showdown = "blacksludge"},
    {id = "shedShell", family = "trap", reachable = false, wired = false, showdown = "shedshell"},
    {id = "balmMushroom", family = "none", reachable = false, wired = true, showdown = ""},
    {id = "cometShard", family = "none", reachable = false, wired = true, showdown = ""},
}

function PickupHeld.has(effects, mon, item)
    return effects:active(mon) and mon:isAlive() and mon.heldItem == item
end

function PickupHeld.row(id)
    for _, row in ipairs(PickupHeld.native) do
        if row.id == id then return row end
    end
end

local function untransformedDitto(effects, mon)
    return mon.species == "ditto" and effects.battle.conditions:speciesOf(mon) == "ditto"
end

function PickupHeld.speed(effects, mon, value)
    if PickupHeld.has(effects, mon, "ironBall") then
        return BattleEffects.fixedRound(value, 2048)
    end
    if PickupHeld.has(effects, mon, "quickPowder") and untransformedDitto(effects, mon) then
        return value * 2
    end
    return value
end

-- The pinned Iron Ball onEffectiveness makes Ground neutral against a Flying
-- holder, including its other type. Levitate bypass is a separate immunity gate.
function PickupHeld.matchup(effects, kind, mon)
    if kind == "ground" and PickupHeld.has(effects, mon, "ironBall")
        and effects.battle:hasType(mon, "flying") then
        return 1
    end
    return nil
end

function PickupHeld.event(effects, mon, side)
    if PickupHeld.has(effects, mon, "leftovers") or PickupHeld.has(effects, mon, "blackSludge") then
        local item <const> = mon.heldItem
        return {kind = item, order = 5, suborder = 4,
            owner = "effects", side = side, pokemon = mon}
    end
    if PickupHeld.has(effects, mon, "toxicOrb") then
        return {kind = "toxicOrb", order = 28, suborder = 3,
            owner = "effects", side = side, pokemon = mon}
    end
end

local function healFraction(effects, mon, divisor, line)
    -- Gen V raises a positive heal of at most 1 HP to 1 before truncating.
    local amount <const> = math.max(1, mon.maxHP // divisor)
    local before <const> = mon.hp
    mon:heal(amount)
    if mon.hp > before then effects.battle:say(line) end
    return mon.hp - before
end

function PickupHeld.residual(effects, event)
    if event.consumed then
        return
    end
    event.consumed = true
    local mon <const> = event.pokemon
    if event.kind == "leftovers" then
        if not PickupHeld.has(effects, mon, "leftovers") then return end
        healFraction(effects, mon, 16, mon.name .. " restored HP with Leftovers!")
        return
    end
    if event.kind == "blackSludge" then
        if not PickupHeld.has(effects, mon, "blackSludge") then return end
        if effects.battle:hasType(mon, "poison") then
            healFraction(effects, mon, 16, mon.name .. " restored HP with Black Sludge!")
            return
        end
        if effects:effectiveAbility(mon) == 98 then return end
        local amount <const> = mon.maxHP // 8
        if amount <= 0 then return end
        effects:damage(mon, amount, "condition")
        effects.battle:say(mon.name .. " was hurt by Black Sludge!")
        return
    end
    if event.kind == "toxicOrb" then
        if not PickupHeld.has(effects, mon, "toxicOrb") then return end
        if mon.status or effects:statusImmunity(mon, "badPoison") then return end
        if effects.battle:hasType(mon, "poison") or effects.battle:hasType(mon, "steel") then return end
        mon.status = "badPoison"
        mon.statusTurns = 0
        mon.sleepDuration = 0
        effects.battle:say(mon.name .. " was badly poisoned by the Toxic Orb!")
    end
end

-- Light Ball and Thick Club use the party species, matching Showdown
-- baseSpecies. Transform does not rewrite it. The live attackStat hook
-- still reads the current forme until it calls this function.
function PickupHeld.attack(effects, attacker, move, value)
    if not move or (move.category ~= "physical" and move.category ~= "special") then
        return value
    end
    if PickupHeld.has(effects, attacker, "lightBall")
        and attacker.species == "pikachu" then
        return value * 2
    end
    if move.category == "physical" and PickupHeld.has(effects, attacker, "thickClub")
        and (attacker.species == "cubone" or attacker.species == "marowak") then
        return value * 2
    end
    return value
end

function PickupHeld.defense(effects, mon, move, value)
    if not move or move.category ~= "physical" then return value end
    if PickupHeld.has(effects, mon, "metalPowder") and untransformedDitto(effects, mon) then
        return value * 2
    end
    return value
end

function PickupHeld.basePower(effects, attacker, move, power)
    if not attacker or not move or not power or power <= 0 then return power end
    local kind <const> = typePower[attacker.heldItem]
    if kind and move.type == kind and PickupHeld.has(effects, attacker, attacker.heldItem) then
        return BattleEffects.chain(power, 4915)
    end
    return power
end

function PickupHeld.critStages(mon)
    if mon.heldItem == "luckyPunch" and mon.species == "chansey" then return 2 end
    if mon.heldItem == "stick" and mon.species == "farfetchd" then return 2 end
    return 0
end

-- Quick Claw is +0.1 on a 20 percent roll inside priority 0. Lagging Tail is
-- -0.1. Neither call changes the Speed stat.
function PickupHeld.fractionalPriority(effects, mon, priority, roll)
    if PickupHeld.has(effects, mon, "laggingTail") then return -0.1 end
    if PickupHeld.has(effects, mon, "quickClaw") and priority <= 0 and roll < 20 then
        return 0.1
    end
    return 0
end

function PickupHeld.guaranteesEscape(effects, mon)
    return PickupHeld.has(effects, mon, "smokeBall")
end

-- Non-item evolution is blocked. Kadabra keeps its trade. Stones are not blocked.
function PickupHeld.blocksEvolution(mon, kind)
    if mon.heldItem ~= "everstone" or kind == "stone" then return false end
    if mon.species == "kadabra" and kind == "trade" then return false end
    return kind == "level" or kind == "trade"
end

function PickupHeld.escapesTrap(effects, mon)
    return PickupHeld.has(effects, mon, "shedShell")
end

function PickupHeld.resistMove(mon, moveType)
    if mon.heldItem == "shucaBerry" and moveType == "ground" then return true end
    if mon.heldItem == "payapaBerry" and moveType == "psychic" then return true end
    return false
end
