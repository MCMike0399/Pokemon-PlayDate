-- Composition only: source owners retain their plans, transactions and leases.
-- Import after EventState; install after ordinary Cerulean content registration.
import "game/ceruleanStory"
import "game/lateKantoStory"
import "game/ceruleanRoutes"
import "game/ceruleanRoutesState"
import "game/tutorialEscort"
KantoScenes = {}
local installed = false
local BILL <const> = "pokered:BILLS_HOUSE:objects:"
local NERD <const> = "pokered:MT_MOON_B2F:objects:1"
local GUIDE <const> = "pokered:PEWTER_CITY:objects:5"
local PC <const> = "pokered:BILLS_HOUSE:hidden_events:1"
local storyZones = { ["pokered:BILLS_HOUSE"]=true, ["pokered:MT_MOON_B2F"]=true }

-- Pokered object ids. Visibility is compiled into quest conditions because
-- SourceActors.appearsIf only evaluates quest and trainer groups.
local PALLET_OAK <const> = "pokered:PALLET_TOWN:objects:1"
local LAB_RIVAL <const> = "pokered:OAKS_LAB:objects:1"
local BALLS <const> = {
    ["pokered:OAKS_LAB:objects:2"] = "charmander",
    ["pokered:OAKS_LAB:objects:3"] = "squirtle",
    ["pokered:OAKS_LAB:objects:4"] = "bulbasaur",
}
local LAB_OAK1 <const> = "pokered:OAKS_LAB:objects:5"
local LAB_DEX <const> = {
    ["pokered:OAKS_LAB:objects:6"] = true,
    ["pokered:OAKS_LAB:objects:7"] = true,
}
local LAB_OAK2 <const> = "pokered:OAKS_LAB:objects:8"
local DAISY_SIT <const> = "pokered:BLUES_HOUSE:objects:1"
local DAISY_WALK <const> = "pokered:BLUES_HOUSE:objects:2"
local TOWN_MAP <const> = "pokered:BLUES_HOUSE:objects:3"

local function conceal(game)
    -- appearsIf re-reads metadata and then checks this flag. The opposite of
    -- the live value fails this call; the next call is computed again. No new
    -- saved flag is introduced for stage-only actors.
    local flagged = game.session:questFlag("EVENT_GOT_POKEDEX") == true
    return {group="quest", id="EVENT_GOT_POKEDEX", equals=not flagged}
end

local function parcelShowsRival(game)
    -- OaksLab.asm shows the rival again only for the Pokédex request, then
    -- hides him once EVENT_GOT_POKEDEX is set. The scene actor is separate.
    local intro = game.session:getIntro()
    return intro.stage == "done"
        and game.session:questFlag("EVENT_GOT_OAKS_PARCEL") == true
        and game.session:questFlag("EVENT_GOT_POKEDEX") ~= true
        and game.session:inventory():quantity("oaksParcel") > 0
end

local function palletVisibility(event, game)
    if not game or not game.session or not game.session.getIntro then return nil end
    local id = event.id
    local intro = game.session:getIntro()
    local stage = intro.stage
    if LAB_DEX[id] then
        return {group="quest", id="EVENT_GOT_POKEDEX", equals=false}
    end
    if id == TOWN_MAP or id == DAISY_SIT then
        -- Derived from EVENT_GOT_TOWN_MAP only. Pokered also waits for
        -- EVENT_ENTERED_BLUES_HOUSE and stores EVENT_DAISY_WALKING. This
        -- port does not add that saved flag (BluesHouse.asm Daisy script).
        return {group="quest", id="EVENT_GOT_TOWN_MAP", equals=false}
    end
    if id == DAISY_WALK then
        return {group="quest", id="EVENT_GOT_TOWN_MAP", equals=true}
    end
    local species = BALLS[id]
    if species then
        if intro.starter and (species == intro.starter or species == intro.rivalStarter) then
            return conceal(game)
        end
        return nil
    end
    if id == PALLET_OAK then
        -- His scene is the pre_oak north-exit escort. Hidden at choose,
        -- pre_rival, and done. scripts/PalletTown.asm.
        if stage ~= "pre_oak" then return conceal(game) end
        return nil
    end
    if id == LAB_OAK2 then
        -- Shown for the lab_greet entry walk, then replaced by Oak1.
        if stage ~= "lab_greet" then return conceal(game) end
        return nil
    end
    if id == LAB_OAK1 then
        if stage == "pre_oak" or stage == "lab_greet" then return conceal(game) end
        return nil
    end
    if id == LAB_RIVAL then
        local visible = stage == "pre_oak" or stage == "lab_greet" or stage == "choose"
            or stage == "pre_rival" or stage == "rival_fight" or parcelShowsRival(game)
        if not visible then return conceal(game) end
    end
    return nil
end

-- Root folds this into its one content resolver. A nil context means immutable
-- validation/catalog metadata; only an explicit runtime context sees receipts.
function KantoScenes.actorMetadata(definition, event, game)
    local result = {visibility={}}
    local owners = {
        CeruleanStory.actorMetadata(event.id),
        CeruleanRoutes.actorMetadata(event.id,game),
        LateKantoStory.actorMetadata(event.id),
    }
    for _, metadata in ipairs(owners) do
        for _, condition in ipairs(metadata.visibility or {}) do
            result.visibility[#result.visibility+1] = Party._primitive(condition)
        end
    end
    local pallet = palletVisibility(event, game)
    if pallet then result.visibility[#result.visibility+1] = pallet end
    return result
end

-- Both scene entry points share the same runtime-aware pose reconciliation.
KantoScenes.reconcileActors = CeruleanStory.reconcileActors

function KantoScenes.install()
    assert(not installed, "Kanto scenes already installed")
    -- Field install does not load the Hall chunk. A Hall continue and the
    -- Hall of Fame ceremony load that standalone pdz themselves.
    -- Qualified owners declare membership here. World callbacks remain cheap
    -- boot wiring; they do not imply that scene/text data has been prepared.
    CeruleanStory.install({reconcileActors=KantoScenes.reconcileActors})
    GameBootstrap.yieldIfDue()
    CeruleanRoutes.install({reconcileActors=KantoScenes.reconcileActors})
    GameBootstrap.yieldIfDue()
    SourceEvents.registerWorldHooks(CeruleanRoutes.ROUTE, {
        beforeSpawn=function(game, context)
            local before = game.session:flags().quest
            assert(CeruleanRoutes.initialize(game.session))
            local after = game.session:flags().quest
            -- Only the explicit old-save migration changes actor membership.
            if currentZone.stableID == "pokered:ROUTE_22" and context.actors
                and (before.EVENT_1ST_ROUTE22_RIVAL_BATTLE ~= after.EVENT_1ST_ROUTE22_RIVAL_BATTLE
                    or before.EVENT_ROUTE22_RIVAL_WANTS_BATTLE ~= after.EVENT_ROUTE22_RIVAL_WANTS_BATTLE) then
                context.reconcile = true
            end
            SourceActors.refresh(game,currentZone)
        end,
        explore=CeruleanRoutes.check,
    })
    SourceEvents.registerWorldHooks(BILL.."1", {
        onEnter=function(game)
            if storyZones[currentZone.stableID] then KantoScenes.reconcileActors(game) end
        end,
        onLeave=function(game, destination)
            if currentZone.stableID == "pokered:BILLS_HOUSE" and destination == "pokered:ROUTE_25" then
                assert(CeruleanStory.onHouseExit(game.session))
            end
        end,
    })
    SourceEvents.registerWorldHooks(PC, {
        interact=function(game)
            local p = game.player
            local id = CeruleanStory.pcInteraction(currentZone.stableID,p.gridX,p.gridY,p.facing)
            return id and SourceEvents.dispatch(game,id) or false
        end,
    })
    SourceEvents.registerWorldHooks(NERD, {
        explore=function(game)
            local p = game.player
            local id = CeruleanStory.trigger(game.session,currentZone.stableID,p.gridX,p.gridY)
            return id and SourceEvents.dispatch(game,id) or false
        end,
        suppressEncounters=function(game)
            local p = game.player
            return CeruleanStory.suppressEncounters(game.session,currentZone.stableID,p.gridX,p.gridY)
        end,
    })
    SourceEvents.registerWorldHooks(GUIDE, {actorPositions=TutorialEscortData.actorPositions,
        explore=function(game)
            local id = TutorialEscort.trigger(game)
            return id and TutorialEscort.dispatch(game,id) or false
        end,
        interact=TutorialEscort.tryInteract,
    })
    -- Parked maps stay out through the content-cache pins. Do not wrap
    -- SourceEvents._registerContent; this is the one package registration.
    CeruleanContent.registerPackage("zRemainder", "data/zRemainder/")
    installed = true
end
