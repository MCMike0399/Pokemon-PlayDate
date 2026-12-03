-- Private staged entry-point overlay; never compiled in production.

-- @harness imports-1
import "dev/sliceCatalog"
import "dev/sliceContracts"
import "dev/worldContracts"
import "dev/contracts"
-- The no-argument catalog keeps every suite in one process. world, traversal,
-- event-ui and pewterProviderContracts leave decoded maps and suite tables
-- live, and the Lua heap is already ~13805 KiB when individual-stats-v1
-- tries to publish its score. pd_readcompressed then cannot inflate.
-- Drop the finished suite table and contract zones before the next one.
-- The next checkpoint already collects. Releasing the shared compact
-- catalogue makes event-ui re-verify every map and not return. Disposing
-- the imported cache or collecting retained runtime maps here frees images
-- the frame is still drawing, and the simulator crashes. Modules a later
-- suite calls by name stay installed.
local registerSuite = Contracts.register
local keepSuiteModule = {
    CeruleanRoutesContracts = true,
    CeruleanSceneContracts = true,
    KantoServicesContracts = true,
    PartyBattleContracts = true,
    SessionContracts = true,
}
local function releaseResidentCatalog(fn)
    for key, value in pairs(_G) do
        if type(key) == "string" and type(value) == "table" and key ~= "Contracts"
            and not keepSuiteModule[key] and key:find("Contract", 1, true)
            and value.run == fn then
            _G[key] = nil
        end
    end
    if type(zoneRegistry) == "table" then
        for key, zone in pairs(zoneRegistry) do
            if type(key) == "string" and key:sub(1, 9) == "contract_" and zone ~= currentZone then
                zoneRegistry[key] = nil
            end
        end
    end
end
function Contracts.register(name, run)
    registerSuite(name, function()
        local result = run()
        releaseResidentCatalog(run)
        run = nil
        return result
    end)
end
import "dev/sessionFixture"
import "dev/learnsetContracts"
import "dev/partyContracts"
import "dev/learningContracts"
import "dev/saveContracts"
import "dev/combatContracts"
import "dev/rngPersistenceContracts"
import "dev/growthContracts"
import "dev/itemContracts"
import "dev/sessionContracts"
import "dev/captureContracts"
import "dev/sessionBridgeContracts"
import "dev/partyBattleContracts"
import "dev/shopContracts"
import "dev/captureAnimationContracts"
import "dev/traversalContracts"
import "dev/eventContracts"
import "dev/eventCatalogContracts"
import "dev/pokedexContracts"
import "dev/earlyCombatContracts"
import "dev/runtimeArtContracts"
import "dev/pcContracts"
import "dev/evolutionContracts"
import "dev/healingCompositionContracts"
Contracts.register("learnsets", LearnsetContracts.run)
Contracts.register("collections", PartyContracts.run)
Contracts.register("learning", LearningContracts.run)
Contracts.register("persistence", SaveContracts.run)
Contracts.register("combat", CombatContracts.run)
Contracts.register("rng-persistence", RNGPersistenceContracts.run)
Contracts.register("world", WorldContracts.run)
Contracts.register("growth", GrowthContracts.run)
Contracts.register("items", ItemContracts.run)
Contracts.register("session", SessionContracts.run)
Contracts.register("capture", CaptureContracts.run)
Contracts.register("viridian-slice", SliceContracts.run)
Contracts.register("session-bridge", SessionBridgeContracts.run)
Contracts.register("party-battle", PartyBattleContracts.run)
Contracts.register("shop", ShopContracts.run)
Contracts.register("capture-animation", CaptureAnimationContracts.run)
Contracts.register("traversal", TraversalContracts.run)
Contracts.register("event-ui", EventContracts.run)
Contracts.register("event-catalog", EventCatalogContracts.run)
Contracts.register("pokedex", PokedexContracts.run)
Contracts.register("early-combat", EarlyCombatContracts.run)
Contracts.register("runtime-art", RuntimeArtContracts.run)
Contracts.register("pc-ui", PCContracts.run)
Contracts.register("evolution", EvolutionContracts.run)
Contracts.register("healing-composition", HealingCompositionContracts.run)
import "dev/trainerContracts"
Contracts.register("trainerContracts", TrainerContracts.run)
import "dev/pewterProviderContracts"
Contracts.register("pewterProviderContracts", PewterProviderContracts.run)
import "dev/pewterInstallContracts"
Contracts.register("pewterInstallContracts", PewterInstallContracts.run)
import "dev/eventReceiptContracts"
Contracts.register("eventReceiptContracts", EventReceiptContracts.run)
import "dev/battleLearningContracts"
Contracts.register("battleLearningContracts", BattleLearningContracts.run)
import "dev/battleLearningEvolutionContracts"
Contracts.register("battleLearningEvolutionContracts", BattleLearningEvolutionContracts.run)
import "dev/battleItemContracts"
Contracts.register("battle-items", BattleItemContracts.run)
import "dev/residualRewardProbe"
Contracts.register("native-condition-witness",ResidualRewardProbe.run)
import "dev/conditionCheckpointContracts"
Contracts.register("condition-checkpoints-v1",ConditionCheckpointContracts.run)
import "dev/rewardContracts"
Contracts.register("battle-rewards-v1", RewardContracts.run)
import "dev/individualContracts"
Contracts.register("individual-stats-v1", IndividualContracts.run)
import "dev/specimenContracts"
Contracts.register("specimenContracts", SpecimenContracts.run)
import "dev/specimenTrainerContracts"
Contracts.register("specimenTrainerContracts", SpecimenTrainerContracts.run)
import "dev/specimenOwnershipContracts"
Contracts.register("specimen-ownership", SpecimenOwnershipContracts.run)
import "dev/npcMotionContracts"
if SourceMaps.nameForID("pokered:WARDENS_HOUSE") then
import "dev/strengthBoulderContracts"
Contracts.register("strength-boulder", StrengthBoulderContracts.run)
end
Contracts.register("npcMotionContracts", NPCMotionContracts.run)
import "dev/npcMotionLegacyContracts"
Contracts.register("npcMotionLegacyContracts", NPCMotionLegacyContracts.run)
import "dev/worldViewRollbackContracts"
Contracts.register("worldViewRollbackContracts", WorldViewRollbackContracts.run)
import "dev/heldItemContracts"
Contracts.register("held-items", HeldItemContracts.run)
import "dev/heldLifecycleContracts"
Contracts.register("held-lifecycle", HeldLifecycleContracts.run)
import "dev/abilityContracts"
Contracts.register("early-abilities", AbilityContracts.run)
import "dev/abilityCompatibilityContracts"
Contracts.register("ability-compatibility", AbilityCompatibilityContracts.run)
import "dev/brockMechanicsContracts"
Contracts.register("brock-mechanics", BrockMechanicsContracts.run)

-- @harness imports-2
import "dev/brockMoveBatchContracts"
Contracts.register("brock-move-batch01", BrockMoveBatchContracts.run)
import "dev/brockMoveBatchErrataContracts"
Contracts.register("brock-move-batch01-errata", BrockMoveBatchErrataContracts.run)
import "dev/bideContracts"
Contracts.register("bide", BideContracts.run)
import "dev/traitContracts"
Contracts.register("specimen-sex-light-ball", TraitContracts.run)
import "dev/teachingContracts"
Contracts.register("teaching",TeachingContracts.run)
import "dev/bideTeachingContracts"
Contracts.register("bide-teaching", BideTeachingContracts.run)
import "dev/fieldItemContracts"
Contracts.register("brock-field-items",FieldItemContracts.run)
import "dev/sexAbilityContracts"
Contracts.register("sex-abilities",SexAbilityContracts.run)
import "dev/ownTempoContracts"
Contracts.register("own-tempo",OwnTempoContracts.run)
import "dev/chargeLockContracts"
Contracts.register("charge-lock",ChargeLockContracts.run)
import "dev/hmBattleContracts"
Contracts.register("hm-battle", HMBattleContracts.run)
import "dev/chargeOwnTempoContracts"
Contracts.register("charge-own-tempo",ChargeOwnTempoContracts.run)
import "dev/powerOrderContracts"
Contracts.register("basepower-order",PowerOrderContracts.run)
import "dev/rainContracts"
Contracts.register("rain",RainContracts.run)
import "dev/worrySeedContracts"
Contracts.register("worry-seed",WorrySeedContracts.run)
import "dev/brockIntegrationContracts"
Contracts.register("brock-integration",BrockIntegrationContracts.run)
import "dev/protectContracts"
Contracts.register("protect",ProtectContracts.run)
import "dev/sideContracts"
Contracts.register("sides",SideContracts.run)
import "dev/stageResetContracts"
Contracts.register("stage-reset", StageResetContracts.run)
import "dev/earnedBMoveContracts"
Contracts.register("earned-b-moves", EarnedBMoveContracts.run)
import "dev/selfKOMoveContracts"
Contracts.register("self-ko-moves", SelfKOMoveContracts.run)
import "dev/substituteSeamContracts"
Contracts.register("substitute-seams", SubstituteSeamContracts.run)
import "dev/substituteContracts"
Contracts.register("substitute", SubstituteContracts.run)
import "dev/roostContracts"
Contracts.register("roost",RoostContracts.run)
import "dev/roostPredicateContracts"
Contracts.register("roost-predicates",RoostPredicateContracts.run)
import "dev/poisonFangContracts"
Contracts.register("poison-fang",PoisonFangContracts.run)
import "dev/secondaryContracts"
Contracts.register("secondaries",SecondaryContracts.run)
import "dev/titleRecoveryProbe"
Contracts.register("title-recovery-probe",TitleRecoveryProbe.run)
import "dev/titleRecoveryContracts"
Contracts.register("title-recovery",TitleRecoveryContracts.run)
import "dev/titleArchiveSafetyContracts"
Contracts.register("title-archive-safety",TitleArchiveSafetyContracts.run)
import "dev/catalog"
import "dev/pewterCatalogExporter"
PewterCatalogExporter.register()
import "dev/ceruleanCatalogExporter"
CeruleanCatalogExporter.register()
SourceMaps._releaseSharedCompact()
collectgarbage("collect")
import "dev/ceruleanCatalogContracts"
Contracts.register("cerulean-catalog", CeruleanCatalogContracts.run)
import "dev/comprehensiveCatalogContracts"
Contracts.register("comprehensive-catalog", ComprehensiveCatalogContracts.run)
import "dev/catalogMotionContracts"
Contracts.register("catalog-motion", CatalogMotionContracts.run)
import "dev/catalogAbilityContracts"
Contracts.register("catalog-ability", CatalogAbilityContracts.run)
import "dev/presentationContracts"
Contracts.register("world-presentation", PresentationContracts.run)
import "dev/harness_capture"
import "dev/diagnostics"
import "dev/fixtures"
import "dev/autopilot"
import "dev/harness"

-- @harness imports-3
import "dev/homeLeadContracts"
Contracts.register("home-lead",HomeLeadContracts.run)

-- @harness imports-4
import "dev/itemPCContracts"
Contracts.register("red-pc-items",ItemPCContracts.run)

-- @harness imports-5
import "dev/fieldEncounterContracts"
Contracts.register("field-encounters",FieldEncounterContracts.run)

-- @harness imports-6
import "dev/rewardFaultGuards"
Contracts.register("reward-fault-guards",RewardFaultGuards.run)

-- @harness imports-7
import "dev/weatherRewardWitness"
Contracts.register("weather-reward-witness",WeatherRewardWitness.run)


import "dev/whirlwindContracts"
Contracts.register("whirlwind", WhirlwindContracts.run)
import "dev/moveFailureContracts"
Contracts.register("move-failure", MoveFailureContracts.run)
import "dev/sourceMapContracts"
Contracts.register("source-maps", SourceMapContracts.run)

import "dev/sourceEventContracts"
Contracts.register("source-events",SourceEventContracts.run)
import "dev/sourceTextContracts"
Contracts.register("source-text", SourceTextContracts.run)

import "dev/scriptedNPCContracts"
Contracts.register("scripted-npc", ScriptedNPCContracts.run)

import "dev/genericActorContracts"
Contracts.register("generic-actors", GenericActorContracts.run)
import "dev/sourceMapActivationContracts"
Contracts.register("source-map-activation", SourceMapActivationContracts.run)
import "dev/ceruleanContentContracts"
import "dev/ceruleanStoryContracts"
import "dev/ceruleanSceneContracts"
import "dev/ceruleanRoutesContracts"
import "dev/tutorialEscortContracts"
Contracts.register("cerulean-content", CeruleanContentContracts.run)
Contracts.register("cerulean-story", function() return CeruleanStoryContracts.run(CeruleanSceneContracts.withScene) end)
Contracts.register("cerulean-scenes", CeruleanSceneContracts.run)
Contracts.register("cerulean-routes", CeruleanRoutesContracts.run)
Contracts.register("tutorial-escort", TutorialEscortContracts.run)
import "dev/kantoScenesContracts"
Contracts.register("kanto-scenes", KantoScenesContracts.run)
import "dev/kantoServicesContracts"
Contracts.register("kanto-services", KantoServicesContracts.run)
import "dev/commonAbilityContracts"
Contracts.register("common-abilities", CommonAbilityContracts.run)
import "dev/ceruleanAmbientDialogueContracts"
Contracts.register("cerulean-ambient-dialogue", CeruleanAmbientDialogueContracts.run)
import "dev/entryAbilityContracts"
Contracts.register("entry-abilities", EntryAbilityContracts.run)
import "dev/contactAbilityContracts"
Contracts.register("contact-abilities", ContactAbilityContracts.run)
import "dev/fieldMoveContracts"
Contracts.register("field-moves", FieldMoveContracts.run)
import "dev/fieldWorldContracts"
Contracts.register("field-world", FieldWorldContracts.run)
import "dev/vermilionGiftsContracts"
Contracts.register("vermilion-gifts", VermilionGiftsContracts.run)
import "dev/vermilionStoryFixture"
import "dev/vermilionStoryContracts"
Contracts.register("vermilion-story", function()
    return VermilionStoryContracts.run(VermilionStoryFixture.withScene)
end)
import "dev/daycareContracts"
Contracts.register("daycare", DaycareContracts.run)
import "dev/vermilionPreparationContracts"
Contracts.register("vermilion-preparation", VermilionPreparationContracts.run)
import "dev/vermilionShipContracts"
Contracts.register("vermilion-ship", function()
    return VermilionShipContracts.run(VermilionStoryFixture.withScene)
end)
import "dev/fieldAcquisitionContracts"
Contracts.register("field-acquisition", FieldAcquisitionContracts.run)
import "dev/vermilionAbilityContracts"
Contracts.register("vermilion-abilities", VermilionAbilityContracts.run)
import "dev/vermilionCatalogExporter"
import "dev/midgameCatalogExporter"
import "dev/vermilionCatalogContracts"
Contracts.register("vermilion-catalog", VermilionCatalogContracts.run)
import "dev/caveEncounterContracts"
Contracts.register("cave-encounters", CaveEncounterContracts.run)

import "dev/pickupContracts"
Contracts.register("pickup", PickupContracts.run)
import "dev/grassCutContracts"
Contracts.register("grass-cut", GrassCutContracts.run)
import "dev/vermilionAmbientContracts"
Contracts.register("vermilion-ambient", VermilionAmbientContracts.run)

import "dev/battlePresentationContracts"
Contracts.register("battle-presentation", BattlePresentationContracts.run)
import "dev/approvedQoLContracts"
Contracts.register("approved-qol", ApprovedQoLContracts.run)

-- @harness content-ready
VermilionCatalogExporter.register()
MidgameCatalogExporter.register()
SourceMaps._releaseSharedCompact()
collectgarbage("collect")

-- @harness runtime
harness = Harness

import "dev/npcTradeContracts"
Contracts.register("npc-trades", NPCTradeContracts.run)
import "dev/saffronGuardContracts"
Contracts.register("saffron-guards", SaffronGuardContracts.run)

if SourceMaps.nameForID("pokered:FUCHSIA_CITY") then
import "dev/fieldTravelContracts"
Contracts.register("field-travel", FieldTravelContracts.run)
end

if SourceMaps.nameForID("pokered:POKEMON_TOWER_1F") then
import "dev/sourceEncounterContracts"
Contracts.register("source-encounters", SourceEncounterContracts.run)
end
if SourceMaps.nameForID("pokered:FUCHSIA_CITY") then
import "dev/fieldGearContracts"
Contracts.register("field-gear", FieldGearContracts.run)
end

import "dev/celadonServicesContracts"
Contracts.register("celadon-services", CeladonServicesContracts.run)

-- postgameStory stays out of the production boot chunk. This import registers
-- postgame-statics and boots the Hall continue. The ceremony also calls
-- ensureRuntime; a title Continue never reaches that ceremony.
import "game/postgameStory"
