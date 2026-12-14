#!/usr/bin/env python3
"""Regenerate docs/validation/patch-ledger.md from tools/notes.

Semantic verdicts live in VERDICTS. Mechanical apply state is recomputed
with git apply on every run. From the repository root:

    python3 tools/patch_ledger.py
    python3 tools/patch_ledger.py --check

--check exits 0 only when every patch has one verdict, every evidence
line matches the quoted text, a patch that reverse-applies is APPLIED,
a patch that still applies forward is not APPLIED, and the ledger file
matches this script's output.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "tools" / "notes"
LEDGER = ROOT / "docs" / "validation" / "patch-ledger.md"
BASE = "b456876fe9072c62ffa2ff7d71d03d6419543067"
VERDICT_NAMES = ("APPLIED", "SUPERSEDED", "PENDING", "OBSOLETE")

# One record per tools/notes/*.patch. Keys are paths relative to the repo root.
# evidence is path:line. quote is that line's exact text. regression is empty
# or one sentence naming a behavior a later test should keep.
VERDICTS: dict[str, dict[str, str]] = json.loads(r'''
{
  "tools/notes/lane-a-boulder-push.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/fieldTravelState.lua:85",
    "quote": "        self.pushNpc = options.npc",
    "rationale": "pushNpc is captured at begin, cleared on close, and used for the landing callback instead of the released push token.",
    "regression": ""
  },
  "tools/notes/lane-a-seafoam-current.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/context.lua:233",
    "quote": "    local currentTooFast = CoastStory.currentTooFast(",
    "rationale": "The unsupported-position error is replaced by the CoastStory B4F current predicate fed from the session quest flags.",
    "regression": ""
  },
  "tools/notes/lane-e-ability-message-order.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1692",
    "quote": "            self:deferAbilityLines(function()",
    "rationale": "Contact abilities, endure and afterHit are wrapped in the new Battle:deferAbilityLines, which buffers say() into deferredSecondaryLines so crit/effectiveness lines print first.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-badge-item.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/audio/events.lua:313",
    "quote": "    [\"badge\"] = {score=\"item\", kind=\"jingle\", source=\"home/text.asm:546\", token=\"SFX_GET_ITEM_1\"},",
    "rationale": "The badge cue resolves to SFX_GET_ITEM_1 from home/text.asm:546, matching the generated CUES table entry.",
    "regression": "A badge receipt plays SFX_GET_ITEM_1."
  },
  "tools/notes/lane-e-audio-gaps.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1393",
    "quote": "    if KantoAudio and KantoAudio.playCue then KantoAudio.playCue(\"hall_of_fame\") end",
    "rationale": "All four hunks are present: the hall-of-fame cue, the hall cry, the denied/arrow-tiles cues and the arrow-tiles SFX plus the flute cue.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-heal-count.patch": {
    "verdict": "SUPERSEDED",
    "evidence": "Source/game/kantoAudio.lua:517",
    "quote": "            local events = KantoHeal.plan(count)",
    "rationale": "KantoHeal.plan(count) from healCount emits one healing_machine per party ball then the healed jingle and tail delay, replacing the playSequence approach.",
    "regression": "The Pokemon Center plays one healing-machine click per party member."
  },
  "tools/notes/lane-e-audio-heal-gap.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/kantoAudio.lua:517",
    "quote": "            local events = KantoHeal.plan(count)",
    "rationale": "KantoAudio schedules healing cues through KantoHeal.plan from the new audio/healSchedule module.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-hooks.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/overworldState.lua:235",
    "quote": "            if KantoAudio and KantoAudio.trainerJingle then",
    "rationale": "The trainer and rival jingle, traversal music and the Poké Flute cue are wired at their call sites.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-move-row.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/kantoAudio.lua:486",
    "quote": "                local damage = KantoAttack.cue(attackEffectiveness(battle, victim))",
    "rationale": "attackSound.lua, the three damage scores, the engine priorities and the move-row playback are all in place.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-movesfx-import.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/kantoAudio.lua:6",
    "quote": "import \"audio/moveSfx\"",
    "rationale": "The move SFX import the patch adds sits at the head of kantoAudio.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-player-faint-cry.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/kantoAudio.lua:470",
    "quote": "                local species = battle.player and battle.player.species",
    "rationale": "The player-faint branch defers the cry until the move row finishes through pendingCry/pendingCryFrames, with the observer fields reset on a new battle.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-pokedex-cry.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/pokedexState.lua:64",
    "quote": "function PokedexState:playShownCry()",
    "rationale": "playShownCry exists and both enter-by-species and openEntry call it on the entry phase.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-receipt-fanfare.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/eventState.lua:54",
    "quote": "        local fanfare = KantoAudio and KantoAudio.receiptCue and KantoAudio.receiptCue(page.label) or nil",
    "rationale": "Receipt labels resolve a fanfare cue that Dialog then plays with a sound-length hold.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-sequencer.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/kantoAudio.lua:255",
    "quote": "local function sfxFrames(name)",
    "rationale": "moveSfxData.lua, moveSfx.lua, and eventMaps.bin exist and kantoAudio has the sfxFrames/enqueueSFX/playSequence/pumpSFX chain wired into a move cue plus damage sequence.",
    "regression": ""
  },
  "tools/notes/lane-e-audio-source-cries.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/eventState.lua:277",
    "quote": "        if step.cue == \"cry\" and KantoAudio and KantoAudio.playCry then",
    "rationale": "A source-audio cry step plays the species cry while still recording the gap entry that contracts read.",
    "regression": ""
  },
  "tools/notes/lane-e-bag-yen.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/bagState.lua:414",
    "quote": "    GbFont.drawMoneyRight(\"¥\" .. self.game.session:inventory():money(), 388, 8)",
    "rationale": "The bag money line is drawn through GbFont.drawMoneyRight with the yen glyph.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-back-pic.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:1151",
    "quote": "    self.playerBackImage:drawScaled(x, y, scale)",
    "rationale": "drawPlayerBack uses one scaled draw of the stored pic with no second bitmap, and TutorialDemoArt.flatBack renders the old man back pic without dithering.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-font.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:455",
    "quote": "    self:syncMessage()",
    "rationale": "BattleScene:draw syncs the message before painting and Dialog:draw accepts a settled page, so narration keeps the GB font.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-intro-slide.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:557",
    "quote": "    local sliding = self:silhouetteOffset() > 0",
    "rationale": "The slide phase suppresses both sprites and the HUD while the silhouettes cross the field.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-item-use-text.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:2315",
    "quote": "        self:say(playerName..\" used \"..item.name..\"!\")",
    "rationale": "Both item-use branches now say <PLAYER> used <ITEM>! with no on <MON>! row, and the X-item branch adds the two-row stat rise line.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-menu-text-dismiss.patch": {
    "verdict": "APPLIED",
    "evidence": "tools/harness/parcel_journey.py:368",
    "quote": "            for _ in range(6):",
    "rationale": "The journey's select loop presses A through battle message text and then waits on the command menu with the widened frame bound.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-message.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/ui/dialog.lua:251",
    "quote": "    if self.shownFrames < 10 then",
    "rationale": "The typewriter-completion guard, pageShown reset and 10-frame minimum are present; the later revision only dropped the stale held-button advance.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-slide-in.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:400",
    "quote": "        self:present(\"silhouetteEnter\")",
    "rationale": "The pendingSilhouette handshake in Battle:present/advance and the full openingSlide, silhouetteOffset, updateOpeningSlide and drawPlayerBack slide are present in battle.lua and battleScene.lua.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-text-flicker.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:699",
    "quote": "    gfx.clearClipRect()",
    "rationale": "drawBattleField clears the clip rect and stencil before filling the message box, so the iris no longer cuts the border.",
    "regression": ""
  },
  "tools/notes/lane-e-battle-win-text.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1926",
    "quote": "                self:say(\"Enemy \" .. pokemon.name .. \"\\nfainted!\")",
    "rationale": "The enemy faint line is the two-row Enemy page and the wild victory no longer sets a You won the battle page.",
    "regression": ""
  },
  "tools/notes/lane-e-blackout-pages.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:2027",
    "quote": "            self.message = playerName .. \" is out of\\nuseable POKéMON!\\f\"",
    "rationale": "The blackout message uses a form feed between the two paragraphs, so the blacked-out text pages instead of leaving a blank row.",
    "regression": "The blackout message pages from the out-of-POKEMON line to the blacked-out line."
  },
  "tools/notes/lane-e-blackout.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/battleState.lua:149",
    "quote": "            if blackout then return end",
    "rationale": "finish returns early on blackout so the rival's victory line does not resume, and the blackout page text is in battle.lua.",
    "regression": "A loss outside the lab prints the out-of-usable-POKEMON pages and does not resume the trainer's lost line."
  },
  "tools/notes/lane-e-brine.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/effects.lua:353",
    "quote": "    if move.name==\"BRINE\" and power>0 and defender and defender.maxHP",
    "rationale": "Base power doubles at or below half HP in the shared base-power path, and moveSupport records brine as standard damage rather than a gap.",
    "regression": ""
  },
  "tools/notes/lane-e-cable-club-dialog.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1936",
    "quote": "    local cableClub <const> = {",
    "rationale": "The cableClub program built here is installed on the eleven center receptionists the patch lists.",
    "regression": ""
  },
  "tools/notes/lane-e-capture-origin-stub.patch": {
    "verdict": "APPLIED",
    "evidence": "tools/tests/test_capture_followup.py:114",
    "quote": "    battle = { machine = { current = function() return nil end }, message = nil },",
    "rationale": "The probe supplies the phase-less machine and message cache the capture draw path now reads.",
    "regression": ""
  },
  "tools/notes/lane-e-cave-encounter-memory.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/world/sourceMapProvider.lua:68",
    "quote": "        options.sliceBindings = nil",
    "rationale": "SourceMaps.isolated now takes overrides, createZone drops sliceBindings for terrain fixtures, PewterWorld.isolated forwards overrides, and the contracts build MtMoon1F via the packed isolated path.",
    "regression": ""
  },
  "tools/notes/lane-e-cerulean-thief-trigger.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/ceruleanRoutes.lua:245",
    "quote": "        if not thiefBeaten and not thiefHidden and not game.session:trainerDefeated(THIEF)",
    "rationale": "The thief trigger now stops once EVENT_BEAT_CERULEAN_ROCKET_THIEF or TOGGLE_CERULEAN_ROCKET is set.",
    "regression": ""
  },
  "tools/notes/lane-e-champion-rematch.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1198",
    "quote": "            game.session:setTrainerDefeated(data.champion.id, false)",
    "rationale": "The champion's defeated bit is cleared before the rematch plan is chosen so the after-text no longer wins.",
    "regression": ""
  },
  "tools/notes/lane-e-champion-rival-starter.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/trainerEvents.lua:205",
    "quote": "        created:usePartyMoves(Pokemon.trainerMovesFor(mon.species, mon.level, value.definition.class_source, index, intro and intro.rivalStarter))",
    "rationale": "Champion team moves are built from intro.rivalStarter, matching wRivalStarter rather than the player's starter.",
    "regression": ""
  },
  "tools/notes/lane-e-confuse-ray.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/dsl.lua:377",
    "quote": "            if onlyConfuse then battle:say(\"But it failed!\") end",
    "rationale": "ApplyStatus reports But it failed! when a confuse-only status move hits an already confused target.",
    "regression": ""
  },
  "tools/notes/lane-e-continue-e-acute.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/gbFont.lua:107",
    "quote": "        if char == \"é\" and size == nil then",
    "rationale": "The acute e draws through the full 20x13 tileImage cell when no fit size was requested, avoiding the detached accent.",
    "regression": ""
  },
  "tools/notes/lane-e-continue-prompt.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/ui/dialog.lua:315",
    "quote": "    -- home/text.asm:214 PromptText does ldcoord_a 18, 16.",
    "rationale": "The two added source-comment lines about PromptText and the blinking arrow are present in Dialog:draw.",
    "regression": ""
  },
  "tools/notes/lane-e-conversion.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/conditions.lua:454",
    "quote": "function BattleConditions:conversion()",
    "rationale": "Conversion changes the user's type from one of its own moves through a dedicated battle-condition owner.",
    "regression": ""
  },
  "tools/notes/lane-e-counter.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1801",
    "quote": "        if self.currentMoveKey==\"counter\" then",
    "rationale": "Counter applies twice the stored physical counterDamage, fails when none is stored, effects.hit records it, conditions.endRound clears it, and moveSupport lists counter as engine-dsl.",
    "regression": ""
  },
  "tools/notes/lane-e-cut.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/moves.lua:139",
    "quote": "    cut = function()",
    "rationale": "HM01 CUT exists as a 50-power NORMAL physical move with no extra effect.",
    "regression": ""
  },
  "tools/notes/lane-e-departed-sprite-release.patch": {
    "verdict": "SUPERSEDED",
    "evidence": "Source/data/ceruleanContent.lua:187",
    "quote": "                or key:sub(1, 8) == \"endgame_\"",
    "rationale": "The release now drops every factory slot that is a cerulean_, endgame_ or rendered-cache entry in one predicate pass, which covers the published endgame_ keys the patch targeted.",
    "regression": "Leaving an endgame map drops cached actor art before the next map installs."
  },
  "tools/notes/lane-e-dialog-font.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/ui/dialog.lua:96",
    "quote": "function Dialog.paginate(text)",
    "rationale": "Dialog is now the pokered two-row tile box: wrapLine/paginate, per-page endings from EventText, and the blinking arrow in row two all landed.",
    "regression": ""
  },
  "tools/notes/lane-e-door-census-zone-doors.patch": {
    "verdict": "APPLIED",
    "evidence": "tools/device/door_census.py:170",
    "quote": "def _zone_door_table(text, start):",
    "rationale": "The census gained the zone() door-table scanner this patch adds, so Pallet's helper doors are inventoried.",
    "regression": ""
  },
  "tools/notes/lane-e-door-fade-oom.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/overworldState.lua:412",
    "quote": "        gfx.setStencilPattern(t < 1 / 3 and DOOR_FADE_7_8 or DOOR_FADE_1_2, 0, 0)",
    "rationale": "drawDoorFade uses fixed stencil patterns instead of image:drawFaded, which allocated a temporary bitmap.",
    "regression": "A door fade must not abort with an out-of-memory error."
  },
  "tools/notes/lane-e-dream-eater.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/effects.lua:274",
    "quote": "    if key==\"dreamEater\" and defender.status~=\"sleep\" then return false end",
    "rationale": "Dream Eater is refused unless the target is asleep.",
    "regression": ""
  },
  "tools/notes/lane-e-e4-door-lock.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:111",
    "quote": "    if flags[room.flag] then",
    "rationale": "entranceAction returns dont-run when the room flag is set, and check() keeps the south door shut after the win with lock/autowalk gated on beaten.",
    "regression": ""
  },
  "tools/notes/lane-e-effect-message-order.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1765",
    "quote": "        self:flushSecondaryLines()",
    "rationale": "Secondary narration is deferred and flushed after the crit and effectiveness lines.",
    "regression": ""
  },
  "tools/notes/lane-e-endgame-sprite-release.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/ceruleanContent.lua:187",
    "quote": "                or key:sub(1, 8) == \"endgame_\"",
    "rationale": "releaseDepartedStrips drops endgame_ keys as well as cerulean_ ones.",
    "regression": ""
  },
  "tools/notes/lane-e-evolution-cancel-hint.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/evolutionState.lua:118",
    "quote": "    self.dialog:draw()",
    "rationale": "The draw body now goes straight from the scaled image to the dialog with no B: Stop evolution text, and the removal-only patch reverse-applies.",
    "regression": ""
  },
  "tools/notes/lane-e-exp-all.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/pokemon.lua:1476",
    "quote": "function Pokemon:gainXP(amount, allowFainted)",
    "rationale": "rewards.lua reads the expAll bag quantity, splits the award, and passes allowFainted through gainXP and calcExpGain.",
    "regression": ""
  },
  "tools/notes/lane-e-exp-points-text.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1957",
    "quote": "                self:say(mon.name .. \" gained\\n\" .. row.xp .. \" EXP. Points!\")",
    "rationale": "Award narration uses the two-row _GainedText/_ExpPointsText phrasing, and the growth contract and reward HUD expect the same string.",
    "regression": ""
  },
  "tools/notes/lane-e-facility-spinner.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/rocketHideoutStoryController.lua:146",
    "quote": "function RocketHideoutStoryController.clearFacilityArrows(state)",
    "rationale": "clearFacilityArrows and swapFacilitySpinnerTiles exist and update swaps arrows by remaining step parity.",
    "regression": ""
  },
  "tools/notes/lane-e-faint-order.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1928",
    "quote": "                self:say(pokemon.name .. \" fainted!\")",
    "rationale": "present('faint') is requested before the fainted line, and the say now sits in the enemy/player branch after the drain and slide.",
    "regression": "The fainted line waits until the HP bar and the faint slide have finished."
  },
  "tools/notes/lane-e-flower-tile-03.patch": {
    "verdict": "APPLIED",
    "evidence": "tools/generate_kanto_maps.py:368",
    "quote": "        tiles[0x03] = tile_grids(decode_png(reference.bytes('gfx/tilesets/flower/flower1.png')))[0]",
    "rationale": "decode_map overrides animated flower tile $03 with flower1 for TILEANIM_WATER_FLOWER tilesets, guarded by the settings[4] check.",
    "regression": ""
  },
  "tools/notes/lane-e-fly-contract-release.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/dev/fieldTravelContracts.lua:128",
    "quote": "function releaseRetainedCityResidue()",
    "rationale": "The retained-residue release helper and the releaseDepartedCity call between the Cerulean and Pewter legs are present as the patch describes.",
    "regression": ""
  },
  "tools/notes/lane-e-fly-release-before-build.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/fieldTravelRequests.lua:163",
    "quote": "    request.zone = nil",
    "rationale": "Fly drops the departed city before the destination is decoded and rebuilds it from the origin key on rollback.",
    "regression": ""
  },
  "tools/notes/lane-e-fossil-item.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/domain/sessionCodec.lua:232",
    "quote": "        data.wFossilItem = fossilItemByte(data.questFlags)",
    "rationale": "The saved wFossilItem byte is derived from the quest flags and validated against them on load.",
    "regression": ""
  },
  "tools/notes/lane-e-gift-menu-input.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/eventState.lua:500",
    "quote": "    if self:valid() and self:isTop() and self.menu.isActive and self.phase~=\"heal-confirm\" then",
    "rationale": "EventState:handleInput forwards buttons to the active menu for non-heal-confirm phases and draw renders that menu, so the MEW/fossil gift list takes input.",
    "regression": ""
  },
  "tools/notes/lane-e-giovanni-bag-full.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:704",
    "quote": "            plan.steps[#plan.steps + 1] = {op = \"dialog\", labels = copy(row.reward_full)}",
    "rationale": "The bag-full branch no longer sets plan.status = \"bag-full\"; it queues the no-room dialog step, with the explanatory comment naming both the missing label and the crash.",
    "regression": ""
  },
  "tools/notes/lane-e-gym-terrain-tones.patch": {
    "verdict": "APPLIED",
    "evidence": "tools/terrain_atlases/pixels.py:10",
    "quote": "def bit(rows, policy, x, y, tones=None):",
    "rationale": "quadrant_tones/tone_suffix in the atlas generator plus the bit() resolver and Source/data/terrainToneOverrides.json implement the approved GYM tones.",
    "regression": ""
  },
  "tools/notes/lane-e-hall-continue-boot.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/postgameStory.lua:762",
    "quote": "    PostgameStory.boot()",
    "rationale": "The harness branch now also calls PostgameStory.boot(), which is what wraps the title Continue.",
    "regression": ""
  },
  "tools/notes/lane-e-hall-continue-lazy.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/saves.lua:151",
    "quote": "local function loadHallContinue(candidate)",
    "rationale": "postgameStory is no longer imported at boot by kantoScenes or lateKantoStory, and Continue loads the standalone pdz only when the save is on the Hall of Fame map.",
    "regression": ""
  },
  "tools/notes/lane-e-hall-continue.patch": {
    "verdict": "SUPERSEDED",
    "evidence": "Source/game/saves.lua:175",
    "quote": "    playdate.file.run(folder .. name)",
    "rationale": "KantoScenes no longer imports or calls PostgameStory; a Hall continue instead runs the standalone postgameStory chunk from the save path.",
    "regression": "A Hall of Fame save loads the postgame chunk on Continue."
  },
  "tools/notes/lane-e-hall-of-fame-draw.patch": {
    "verdict": "OBSOLETE",
    "evidence": "Source/game/endgameStory.lua:491",
    "quote": "        {text = stats.name or \"RED\", col = 7, row = 2},",
    "rationale": "A later decision keeps the player name at row 2 and moves the credits to a white-band draw in creditsDraw.lua:96-108, so this patch's row 3 nudge and fill-white text over a black fill would now be wrong.",
    "regression": "The Hall card keeps the player name on row 2."
  },
  "tools/notes/lane-e-hall-rematch-commit.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/postgameStory.lua:580",
    "quote": "    if game.session:questFlag(caveHide) == true then",
    "rationale": "PostgameStory.checkHall clears the cave-guy hide flag before dispatching the Oak rematch program so the plan's write is a real false-to-true.",
    "regression": ""
  },
  "tools/notes/lane-e-harness-completion-snapshot.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/dev/harness.lua:648",
    "quote": "    local function settledCommandSnapshot(worldGame)",
    "rationale": "A finished command records the settled player/zone snapshot instead of an empty stub, for any completed command rather than only the last one.",
    "regression": ""
  },
  "tools/notes/lane-e-harness-trace-handle.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/dev/harness.lua:680",
    "quote": "        if opened and handle then traceFile = handle end",
    "rationale": "The trace file is opened once through a cached handle and closed in finish, instead of opening per frame.",
    "regression": ""
  },
  "tools/notes/lane-e-healing-machine-balls.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/eventArt.lua:36",
    "quote": "        rows[y]=cell:gsub(\"1\",\"w\")..string.rep(\".\",8)",
    "rationale": "The heal machine cells now remap shade 1 to white and the healing composition contract asserts the ball centre and monitor bar samples are white.",
    "regression": ""
  },
  "tools/notes/lane-e-hof-continue-release.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/world/sourceMaps.lua:843",
    "quote": "function SourceMaps.releaseRetainedExcept(name)",
    "rationale": "SourceMaps.releaseRetainedExcept, PostgameStory.releaseContinueData and the saves.lua continue path that calls both then collects are all present.",
    "regression": ""
  },
  "tools/notes/lane-e-hof-continue.patch": {
    "verdict": "OBSOLETE",
    "evidence": "tools/tests/test_lane_e_postgame_residency.py:61",
    "quote": "        self.assertNotIn(\"ensureRuntime\", install)",
    "rationale": "Commit 8e39bc2a deliberately removed the eager ensureRuntime from KantoScenes.install so a field boot never decodes the postgame chunk (it caused field-move and grass-cut OOM); the residency test asserts that absence, so re-adding the retry would regress a shipped memory decision.",
    "regression": "A field boot does not decode the postgame chunk through KantoScenes.install."
  },
  "tools/notes/lane-e-hof-credits-fidelity.patch": {
    "verdict": "SUPERSEDED",
    "evidence": "Source/game/creditsDraw.lua:11",
    "quote": "function EndgameStory.expandPokeredText(text)",
    "rationale": "The credits text/scroll fidelity work is live but was relocated into a lazily loaded creditsDraw module (expandPokeredText, accent é, bands, mon shades, drawCredits) with creditsPlayer shownHold and eventState calling drawCredits, so endgameStory.lua no longer holds those functions.",
    "regression": ""
  },
  "tools/notes/lane-e-hp-drain-menu.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:726",
    "quote": "    elseif self.battle:isAwaitingCommand() and not self:isVitalsBlocking() then",
    "rationale": "The FIGHT/command list is gated on isVitalsBlocking so the HP bar finishes draining before the command menu paints.",
    "regression": ""
  },
  "tools/notes/lane-e-hyper-beam-recharge.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1781",
    "quote": "        if move.recharge and attacker:isAlive() then",
    "rationale": "The recharge flag no longer requires a living defender, and the host test expects recharge after a KO.",
    "regression": ""
  },
  "tools/notes/lane-e-indigo-heal.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/healingComposition.lua:10",
    "quote": "    if zone.stableID == \"pokered:INDIGO_PLATEAU_LOBBY\" then",
    "rationale": "HealingComposition.layout has an Indigo Plateau lobby branch that places the monitor and ball offsets.",
    "regression": ""
  },
  "tools/notes/lane-e-indigo-reset.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1058",
    "quote": "            game.session:setTrainerDefeated(room.id, false)",
    "rationale": "The Indigo lobby reset clears each elite four trainer bit as well as the quest flags.",
    "regression": ""
  },
  "tools/notes/lane-e-lance-walk.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:867",
    "quote": "                return {status = \"ready\", simulated = true, steps = steps}",
    "rationale": "The Lance corridor plan is flagged simulated so the solid cells are walked by the script rather than blocked.",
    "regression": ""
  },
  "tools/notes/lane-e-learn-box-name.patch": {
    "verdict": "OBSOLETE",
    "evidence": "Source/game/learningState.lua:189",
    "quote": "        \"trying to learn\\n\" .. name .. \"!\",",
    "rationale": "The tree keeps the pokered two-row, multi-page YES/NO contract where the move name arrives on the following page, and tools/tests/test_lane_k_learn_name.py:1-6 explicitly records that this patch stays unapplied.",
    "regression": "The move name arrives on the next page. Putting it on the opened two-row page contradicts the learn-box contract."
  },
  "tools/notes/lane-e-learn-forget-boxes.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/learningState.lua:196",
    "quote": "    self.askEndings = { \"cont\", \"para\", \"cont\", \"para\", \"cont\", \"done\" }",
    "rationale": "The per-page askEndings table and the GB drawLearnBox/drawMoveList/drawYesNo helpers are in the file.",
    "regression": ""
  },
  "tools/notes/lane-e-learn-forget-sequence.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/learningState.lua:263",
    "quote": "            { text = \"1, 2 and...\", ending = \"pause\", sound = \"SFX_SWAP\" },",
    "rationale": "The forget list commits on selection with no confirmation page, emits the one-two/poof/forgot/and/learned pages, and Dialog implements the pause ending with TEXT_PAUSE_FRAMES.",
    "regression": ""
  },
  "tools/notes/lane-e-learn-pages.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/learningState.lua:187",
    "quote": "    self.askPages = {",
    "rationale": "The learn prompt is paginated and the YES/NO menu stays inactive until the last page.",
    "regression": ""
  },
  "tools/notes/lane-e-link-cable-celadon-4f.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/items.lua:141",
    "quote": "        celadonMart4FClerkText = { \"pokeDoll\", \"fireStone\", \"thunderStone\", \"waterStone\", \"leafStone\", \"linkCable\" },",
    "rationale": "The Celadon 4F clerk stocks the LINK CABLE beside the four stones at the stone price.",
    "regression": ""
  },
  "tools/notes/lane-e-lorelei-stale-bit.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1047",
    "quote": "        if game.session:questFlag(\"EVENT_BEAT_LORELEIS_ROOM_TRAINER_0\") ~= true then",
    "rationale": "Entering Lorelei's room clears a stale trainer-defeated bit unless the beat flag is already set.",
    "regression": "Lorelei's room does not replay her after-text from a stale trainer bit."
  },
  "tools/notes/lane-e-mart-list-fidelity.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/martList.lua:17",
    "quote": "MartList.PRICE_COLUMN = 11",
    "rationale": "The pokered mart module exists in full and ShopState routes browse/result through it, so the list, money box and message box are the source ones.",
    "regression": ""
  },
  "tools/notes/lane-e-menu-font.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/ui/menu.lua:83",
    "quote": "    gfx.fillRect(x + 4, y + 4, math.max(1, w - 8), math.max(1, h - 8))",
    "rationale": "BattleMenu:draw builds the 4px black/white frame, loads Asheville-Sans-14-Bold and uses the filled triangle cursor.",
    "regression": ""
  },
  "tools/notes/lane-e-message-queue-confirm.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:305",
    "quote": "        local ready = self.messageReady",
    "rationale": "The message-ready state is latched before the dialog consumes input, so the finishing A cannot also install the next queued say.",
    "regression": ""
  },
  "tools/notes/lane-e-message-queue.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/ui/dialog.lua:260",
    "quote": "    if playdate.buttonJustPressed(playdate.kButtonA) then",
    "rationale": "Dialog pages now advance only on a new A press, and BattleScriptPhase:handleInput at battle.lua:296-297 also requires buttonJustPressed.",
    "regression": ""
  },
  "tools/notes/lane-e-metronome.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1360",
    "quote": "function Battle:metronome(move)",
    "rationale": "Battle:metronome with the pokeredMove pool and metronomeBanned set is wired from performMove, and moveSupport marks metronome as a battle-condition handler.",
    "regression": ""
  },
  "tools/notes/lane-e-mew-scientist.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/postgameStory.lua:401",
    "quote": "function PostgameStory.tryGift(game)",
    "rationale": "PostgameStory.tryGift dispatches the Cerulean Cave 1F scientist gift when the player faces that actor.",
    "regression": ""
  },
  "tools/notes/lane-e-mewtwo-continue-actor.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/lateKantoStory.lua:66",
    "quote": "local POSTGAME_STATIC_HIDE <const> = {",
    "rationale": "POSTGAME_STATIC_HIDE gives the Cerulean Cave Mewtwo and Power Plant statics boot-chunk hide rules, so Continue validates the actor list.",
    "regression": "A cave save made after beating Mewtwo still continues."
  },
  "tools/notes/lane-e-mimic.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/dsl.lua:647",
    "quote": "function MimicEffect:apply(battle) return battle.conditions:mimic() end",
    "rationale": "Mimic is a DSL effect routed to battle.conditions:mimic(), with the copy restored when the battle's conditions clear.",
    "regression": ""
  },
  "tools/notes/lane-e-minimize.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:138",
    "quote": "    if damage > 0 and move.name == \"STOMP\" and defender and effects and effects.battle",
    "rationale": "MinimizeEffect is a DSL class, moveSupport and move-support.json list minimize as dsl, and Stomp doubles damage against the flag.",
    "regression": ""
  },
  "tools/notes/lane-e-missing-move-cues.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/audio/engine.lua:99",
    "quote": "    if type(name) == \"string\" and name:sub(1, 5) == \"move_\" then",
    "rationale": "Move scores are recognized by sfxPriority's move_ prefix, the faint_fall priority rows are present, Source/audio/packed.lua and all four faint_fall_* plus 160 move_ score files exist in the tree.",
    "regression": ""
  },
  "tools/notes/lane-e-mist.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/conditions.lua:485",
    "quote": "    reflect=5, lightScreen=5, safeguard=5, tailwind=4, mist=5,",
    "rationale": "Mist is a five-turn side condition with its own narration, blocks stat drops in canDropStat, is accepted by the DSL and wired to the move and support table.",
    "regression": ""
  },
  "tools/notes/lane-e-money-yen.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1989",
    "quote": "            self:say(playerName .. \" picked up\\n¥\" .. coins .. \"!\")",
    "rationale": "The Pay Day win page prints the collected yen total with the charmap sign.",
    "regression": ""
  },
  "tools/notes/lane-e-names.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/domain/gameSession.lua:176",
    "quote": "        intro={stage=\"pre_oak\"},playerName=\"RED\",rivalName=\"BLUE\",questFlags={},trainerFlags={},dex={seen={},owned={}},location=start,checkpoint=checkpoint,",
    "rationale": "Session state carries playerName/rivalName, and the codec plus sourceText read them, so chosen names persist.",
    "regression": ""
  },
  "tools/notes/lane-e-nicknames.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1021",
    "quote": "            self.pendingNickname={mon=self.enemy, speciesName=self.enemy.name}",
    "rationale": "Catching queues a pending nickname, BattleState opens it, and every gift hand-off routes through Story.promptNickname.",
    "regression": ""
  },
  "tools/notes/lane-e-nil-player-reentry.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/overworldState.lua:75",
    "quote": "    if not player then return end",
    "rationale": "ExploreSubstate skips the frame while game.player is nil and OverworldState:enter defers the reload assert to reloadAccepted.",
    "regression": ""
  },
  "tools/notes/lane-e-nurse-audio.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/kantoAudio.lua:223",
    "quote": "    if type(dialog) == \"table\" and dialog.isActive then",
    "rationale": "textAdvance type-checks top.dialog before reading isActive, so the EventState page method is not indexed as a Dialog.",
    "regression": ""
  },
  "tools/notes/lane-e-oaks-lab-oak.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/maps.lua:103",
    "quote": "        { gridX = 6, gridY = 2, name = \"OAK\", sprite = \"oak\", facing = \"down\" },",
    "rationale": "Oak's lab spawns the OAK actor at (6, 2) that the patch adds, so the parcel handoff can start.",
    "regression": ""
  },
  "tools/notes/lane-e-pallet-fly-alias.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/domain/fieldTravel.lua:38",
    "quote": "            id = \"pokered:PALLET_TOWN\"",
    "rationale": "normalize rewrites the pre-cutover pallet_town visited id to the source id before the allowed check.",
    "regression": ""
  },
  "tools/notes/lane-e-pallet-tones.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/world/tileRegistry.lua:423",
    "quote": "function TileRegistry:paintPalletField(view)",
    "rationale": "Pallet Town grass is painted per cell by paintPalletField, invoked from WorldView compose/render and applyTiles.",
    "regression": ""
  },
  "tools/notes/lane-e-party-fidelity.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/partyState.lua:374",
    "quote": "function PartyState:drawPartyList(party)",
    "rationale": "The party list is drawn by the two-row-per-member renderer this patch adds.",
    "regression": ""
  },
  "tools/notes/lane-e-party-import.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/partyState.lua:1",
    "quote": "import \"game/gbFont\"",
    "rationale": "partyState imports gbFont at file scope, its drawPartyList and loadStatusScreen runtime imports are gone, and pauseState:drawTrainer no longer imports at runtime.",
    "regression": ""
  },
  "tools/notes/lane-e-party-status-type.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/partyState.lua:270",
    "quote": "function PartyState.typeLines(mon)",
    "rationale": "PartyState.typeLines and the TYPE_NAMES table are present and the stats page draws TYPE1/TYPE2 through StatusScreen.",
    "regression": ""
  },
  "tools/notes/lane-e-pewter-gym-guide.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/overworldState.lua:684",
    "quote": "    game.camera:apply()",
    "rationale": "After the camera snap the enter path applies the offset and re-setImages/marks every NPC dirty, so STAY actors off the origin screen are drawn.",
    "regression": ""
  },
  "tools/notes/lane-e-player-back-scale.patch": {
    "verdict": "SUPERSEDED",
    "evidence": "Source/battle/battleScene.lua:1144",
    "quote": "    local size = 80",
    "rationale": "BattleScene.drawPlayerBack draws the one source pic at an 80px slot with drawScaled, so the patch's second scaled bitmap is not kept.",
    "regression": "Red's back pic fills the 80px battle slot from the single source image."
  },
  "tools/notes/lane-e-player-back.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:582",
    "quote": "            self:drawPlayerBack()",
    "rationale": "Red's back is drawn on the player platform until the first player send-out.",
    "regression": ""
  },
  "tools/notes/lane-e-pokemon-accent.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/sourceText.lua:42",
    "quote": "            result[#result + 1] = \"POKé\"",
    "rationale": "Charmap # expands to POKé and the dialog-font test asserts the accented string.",
    "regression": ""
  },
  "tools/notes/lane-e-pokered-learnsets.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/pokemon.lua:1264",
    "quote": "    return PokeredLearnsets.movesAtLevel(species, level)",
    "rationale": "Initial, trainer, level-up and relearn moves read PokeredLearnsets, the NUM_ATTACKS filter is gone, and the codec validates choices through entriesBetween.",
    "regression": ""
  },
  "tools/notes/lane-e-possessive.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/titleIdle.lua:359",
    "quote": "TitleIdle.LIGATURES = {",
    "rationale": "TitleIdle.LIGATURES/nextTile make the apostrophe-plus-letter pairs one tile, and gbFont, drawTight and Dialog all iterate through nextTile.",
    "regression": ""
  },
  "tools/notes/lane-e-postgame-pickup-continue.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/lateKantoStory.lua:82",
    "quote": "local POSTGAME_PICKUP_HIDE <const> = {",
    "rationale": "The postgame item balls are listed with their PICKUP:<id> flags and actorMetadata returns the matching quest visibility rule.",
    "regression": ""
  },
  "tools/notes/lane-e-postgame-scene-retry.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/hideoutTowerController.lua:54",
    "quote": "    PostgameStory.ensureRuntime()",
    "rationale": "The postgame runtime is re-ensured once advance exists so gift and Mewtwo plans are not empty.",
    "regression": ""
  },
  "tools/notes/lane-e-pursuit-switch.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:952",
    "quote": "    self.selectionKind = nil",
    "rationale": "chooseParty clears selectionKind after the script so completeSelection no longer asserts selection-unresolved.",
    "regression": ""
  },
  "tools/notes/lane-e-razor-wind.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1491",
    "quote": "    if self.currentMoveKey==\"razorWind\" and self.conditions:razorWindCharge() then return nil end",
    "rationale": "performMove consults the razorWindCharge condition the patch adds, which charges one turn then releases.",
    "regression": ""
  },
  "tools/notes/lane-e-recoil-ko.patch": {
    "verdict": "OBSOLETE",
    "evidence": "Source/battle/battle.lua:1097",
    "quote": "        if outcome and outcome ~= \"replacement\" then return outcome end",
    "rationale": "A later commit decided the queued move does resolve after a first-mover recoil KO, the opposite of this patch's early finishRound.",
    "regression": "A first-mover recoil KO still lets the living foe resolve its queued move before the forced switch."
  },
  "tools/notes/lane-e-revisit-leak.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/world/sourceActors.lua:366",
    "quote": "function SourceActors.releaseDepartedProfiles()",
    "rationale": "Per-zone actor profiles are released with the departing world instead of accumulating per visit.",
    "regression": ""
  },
  "tools/notes/lane-e-saffron-gym-pad.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/world/sourceBindings.lua:120",
    "quote": "            local same_room = event.destination.kind == \"map\" and event.destination.map == d.source_map_constant",
    "rationale": "same_room excludes a warp that targets the map it is on from becoming an edge door.",
    "regression": ""
  },
  "tools/notes/lane-e-save-fidelity.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/pauseState.lua:123",
    "quote": "function PauseState:drawSave()",
    "rationale": "The SAVE page loads the standalone saveScreen pdz through drawSave and drops it in releaseSaveScreen; Source/game/saveScreen.lua carries the GB info box.",
    "regression": ""
  },
  "tools/notes/lane-e-save-loading-screen.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/saves.lua:54",
    "quote": "        return true",
    "rationale": "Both save and Hall save pass a draw callback that returns true, so the pause menu frame and save text stay on the LCD instead of the BootTrace loading screen.",
    "regression": ""
  },
  "tools/notes/lane-e-screen-font-grid.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/gbFont.lua:53",
    "quote": "GbFont.FIT = 12",
    "rationale": "The 12/8 fit glyph path and its callers on the title, options, naming, and continue screens are in the tree, with fitImage/drawFitAt/drawFitString taking an extra size argument for the mart list.",
    "regression": ""
  },
  "tools/notes/lane-e-shift-hold.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:280",
    "quote": "        if (self.shiftShown or 0) >= 10 and not self.selectionOpen then",
    "rationale": "The shift menu only takes input after the question has shown for ten frames and no press is already held.",
    "regression": "The A that dismissed the previous line does not answer the SHIFT question."
  },
  "tools/notes/lane-e-shift-prompt.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:2079",
    "quote": "                coroutine.yield(\"shift\", {",
    "rationale": "The shift yield now carries the question as a separate page, and battleScene draws the settled GB-font question beside YES/NO.",
    "regression": "A trainer's about-to-use question stays up with YES/NO instead of B sending the foe out."
  },
  "tools/notes/lane-e-sky-attack.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:1516",
    "quote": "    if self.currentMoveKey==\"skyAttack\" and self.conditions:skyAttackCharge() then return nil end",
    "rationale": "Sky Attack charges with an \"is glowing!\" page and stays hittable, then releases on the next turn.",
    "regression": ""
  },
  "tools/notes/lane-e-static-encounters.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/domain/sourceEncounters.lua:42",
    "quote": "    [\"pokered:CERULEAN_CAVE_B1F:objects:1\"] = {zone_id = \"pokered:CERULEAN_CAVE_B1F\", species = \"mewtwo\", level = 70,",
    "rationale": "Mewtwo, the eight Power Plant voltorb/electrode statics, and Zapdos are all registered with their flags and approach positions.",
    "regression": ""
  },
  "tools/notes/lane-e-status-fidelity.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/partyState.lua:22",
    "quote": "    self:releaseStatusScreen()",
    "rationale": "STATUS and SUMMARY load from the standalone statusScreen pdz and drop the glyph cache when the page closes.",
    "regression": ""
  },
  "tools/notes/lane-e-switchzone-release-before-build.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/world/zone.lua:1201",
    "quote": "    releaseDepartingWorld()",
    "rationale": "switchZone releases the departing view, actors, map runtime, tile grids, recent source content, and audio bed before decoding the destination, and overworldState keeps the departed zone id for the field reload.",
    "regression": ""
  },
  "tools/notes/lane-e-the-end-hold.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/creditsPlayer.lua:15",
    "quote": "local THE_END_HOLD <const> = 300",
    "rationale": "THE END holds 300 Playdate advances before returning to the title.",
    "regression": ""
  },
  "tools/notes/lane-e-tilefactory-image-freeze.patch": {
    "verdict": "APPLIED",
    "evidence": "tools/tests/test_vermilion_preparation.py:133",
    "quote": "            b\"function TileFactory.image(registry, id)\\n\"",
    "rationale": "The test now subtracts the exact TileFactory.image block before the byte comparison.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-defeated-text.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:2002",
    "quote": "            self:say(playerName .. \" defeated\\n\" .. self.trainerName .. \"!\")",
    "rationale": "The defeat page breaks before the trainer name, matching the two source rows.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-fidelity.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/pauseState.lua:88",
    "quote": "            self:drawTrainer()",
    "rationale": "The card moved into the standalone trainerScreen pdz, which PauseState loads for the trainer page and releases on the menu.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-lease.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/eventState.lua:607",
    "quote": "    self:cancelNPCMove()",
    "rationale": "The scripted-walk lease is released before the trainer claims the same actor.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-movesets.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/pokemon.lua:1269",
    "quote": "    return PokeredLearnsets.trainerMoves(species, level, class, index, starter)",
    "rationale": "Pokemon.trainerMovesFor now takes class/index/starter and delegates to PokeredLearnsets.trainerMoves, matching the patch's added line.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-pic.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1258",
    "quote": "        class_source = row.class_source,",
    "rationale": "Trainer rows carry class_source, which lets the trainer card and intro pick the class portrait.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-portrait-flat.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battleScene.lua:1155",
    "quote": "    -- Mon front sprites are flat 1-bit (mode 1, black and white only).",
    "rationale": "drawTrainer carries the patch's added comment recording that trainer portraits stay flat 1-bit rather than taking the shade.lua dither patterns.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-victory-text.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/trainerEvents.lua:235",
    "quote": "        battle.endBattleLines = lines",
    "rationale": "attachBattle resolves the won/prize pages and stores them on the battle, which battle.lua then says before the fade.",
    "regression": ""
  },
  "tools/notes/lane-e-trainer-wants-to-fight.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/battle/battle.lua:411",
    "quote": "            self:say(self.trainerName .. \" wants\\nto fight!\", \"prompt\")",
    "rationale": "The trainer line is the two-row pokered text with a prompt ending, Battle:say accepts the ending, and battleScene:syncMessage passes it through as a dialog entry.",
    "regression": ""
  },
  "tools/notes/lane-e-type-display-names.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/drawnText.lua:30",
    "quote": "function DrawnText.typeName(value)",
    "rationale": "DrawnText maps PSYCHIC_TYPE to PSYCHIC and escapes drawText marks; the move detail, endgame type rows and gbFont all use it.",
    "regression": ""
  },
  "tools/notes/lane-e-victory-boulder.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:35",
    "quote": "    [\"pokered:VICTORY_ROAD_3F:objects:10\"] = {{group = \"quest\", id = \"TOGGLE_VICTORY_ROAD_3F_BOULDER\", equals = false}},",
    "rationale": "This patch only deletes the 2F objects:13 visibility rule; VISIBILITY now jumps from MOLTRES straight to the 3F boulder, and the follow-up decision commit 67fa0de2 keeps it deleted.",
    "regression": "Victory Road 2F keeps the puzzle boulder that can reach the switch at (9, 16)."
  },
  "tools/notes/lane-e-viridian-sight.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:1262",
    "quote": "        sight_range_cells = row.sight or 0, talk_only = (row.sight or 0) == 0, party = copy(row.party), payout = row.payout}",
    "rationale": "talk_only is now derived from the sight range exactly as the patch sets it.",
    "regression": ""
  },
  "tools/notes/lane-e-viridian-sleepy-retrigger-heap.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/dev/harness.lua:452",
    "quote": "    finalSnapshot, interruptedSnapshot, last = nil, nil, nil",
    "rationale": "finish now drops the snapshots and major-collects on every request boundary, not only for journey profiles.",
    "regression": ""
  },
  "tools/notes/lane-e-x-items.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/data/items.lua:39",
    "quote": "        xAccuracy = { [\"id\"] = \"xAccuracy\", [\"symbol\"] = \"X_ACCURACY\", [\"numericId\"] = 46, [\"name\"] = \"X ACCURACY\", [\"keyItem\"] = false, [\"price\"] = 950, [\"category\"] = \"item\", [\"effect\"] = \"statStage\", [\"stat\"] = \"acc\", [\"stages\"] = 1, [\"sellPrice\"] = 475 },",
    "rationale": "All five X items are statStage items, Items.planUse marks them battle-only, and Battle:useItem raises one stage with the source message.",
    "regression": ""
  },
  "tools/notes/lane-e-yen-glyph.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/celadonServicesController.lua:554",
    "quote": "    GbFont.drawMoneyLine(\"MONEY  ¥\" .. state.session:inventory():money(), 204, 8)",
    "rationale": "The money line in the Celadon services box now goes through the charmap-yen helper instead of gfx.drawText.",
    "regression": ""
  },
  "tools/notes/lane-e-yes-no-box.patch": {
    "verdict": "OBSOLETE",
    "evidence": "Source/game/gbFont.lua:139",
    "quote": "    local row = selectedIndex == 2 and 10 or 8",
    "rationale": "A later commit moved NO and its cursor to row 10 because PlaceString advances <NEXT> by two rows, so this patch's row 9 is the contradicted layout.",
    "regression": "NO sits two rows below YES. The patch's row 9 would put the cursor on the wrong cell."
  },
  "tools/notes/lane-e-yes-no-rows.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/gbFont.lua:142",
    "quote": "    GbFont.drawString(\"NO\", 16, 10)",
    "rationale": "drawYesNo places NO on row 10 and keeps the cursor on row 8 for YES.",
    "regression": "Selecting NO draws the cursor on the NO row, not on YES."
  },
  "tools/notes/lane-g-audio-hooks.patch": {
    "verdict": "SUPERSEDED",
    "evidence": "Source/audio/select.lua:139",
    "quote": "            return \"start_menu\"",
    "rationale": "The title cue is in TitleState.update. The pause-menu playSFX hunk is gone; opening the pause menu plays start_menu through KantoEvents.menuCue.",
    "regression": "Opening the pause menu plays the start-menu sound, and the title screen starts its music."
  },
  "tools/notes/lane-k-premerge-type-display-import.patch": {
    "verdict": "APPLIED",
    "evidence": "Source/game/endgameStory.lua:3",
    "quote": "import \"game/drawnText\"",
    "rationale": "drawnText is imported unconditionally instead of behind the DrawnText guard.",
    "regression": ""
  }
}
''')


def patch_paths() -> list[str]:
    return sorted(
        path.relative_to(ROOT).as_posix()
        for path in NOTES.glob("*.patch")
    )


def git_apply(rel: str, reverse: bool) -> bool:
    command = ["git", "apply", "--check", "--whitespace=nowarn"]
    if reverse:
        command.append("--reverse")
    command.append(rel)
    result = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True
    )
    return result.returncode == 0


def mechanical(rel: str) -> str:
    forward = git_apply(rel, reverse=False)
    reverse = git_apply(rel, reverse=True)
    if reverse and not forward:
        return "reverse-applies"
    if forward and not reverse:
        return "forward-applies"
    if forward and reverse:
        return "both"
    return "neither"


def parse_evidence(evidence: str) -> tuple[Path, int]:
    path_text, line_text = evidence.rsplit(":", 1)
    return ROOT / path_text, int(line_text)


def line_at(evidence: str) -> str:
    path, line = parse_evidence(evidence)
    rows = path.read_text(encoding="utf-8").splitlines()
    if line < 1 or line > len(rows):
        raise ValueError(f"{evidence} is outside {path} ({len(rows)} lines)")
    return rows[line - 1]


def problems(rows: list[dict[str, str]]) -> list[str]:
    found = [row["patch"] for row in rows]
    expected = patch_paths()
    errors: list[str] = []
    if found != expected:
        missing = sorted(set(expected) - set(found))
        extra = sorted(set(found) - set(expected))
        if missing:
            errors.append(f"missing verdicts: {len(missing)}")
        if extra:
            errors.append(f"unknown patches: {len(extra)}")
        if len(found) != len(set(found)):
            errors.append("duplicate patch keys")
    for row in rows:
        verdict = row["verdict"]
        if verdict not in VERDICT_NAMES:
            errors.append(f"{row['patch']} has verdict {verdict}")
            continue
        try:
            actual = line_at(row["evidence"])
        except (OSError, ValueError) as exc:
            errors.append(f"{row['patch']}: {exc}")
            continue
        if actual != row["quote"]:
            errors.append(f"{row['patch']} quote does not match {row['evidence']}")
        apply_state = row["mechanical"]
        if verdict == "APPLIED" and apply_state == "forward-applies":
            errors.append(f"{row['patch']} is APPLIED but the patch still applies forward")
        if verdict != "APPLIED" and apply_state == "reverse-applies":
            errors.append(f"{row['patch']} reverse-applies, so the verdict cannot be {verdict}")
    return errors


def load_rows() -> tuple[list[dict[str, str]], dict[str, str]]:
    apply_state = {rel: mechanical(rel) for rel in patch_paths()}
    rows = []
    for rel, state in apply_state.items():
        record = VERDICTS.get(rel)
        if record is None:
            continue
        rows.append({
            "patch": rel,
            "verdict": record["verdict"],
            "evidence": record["evidence"],
            "quote": record["quote"],
            "rationale": record["rationale"],
            "regression": record.get("regression", ""),
            "mechanical": state,
        })
    return rows, apply_state


def cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def render(rows: list[dict[str, str]], apply_state: dict[str, str], errors: list[str]) -> str:
    counts = {name: 0 for name in VERDICT_NAMES}
    mechanical_counts: dict[str, int] = {}
    for state in apply_state.values():
        mechanical_counts[state] = mechanical_counts.get(state, 0) + 1
    for row in rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    lines = [
        "# Patch ledger",
        "",
        f"Base `{BASE}`. Regenerated by `python3 tools/patch_ledger.py`.",
        f"Patches in `tools/notes`: {len(patch_paths())}. Verdicts recorded: {len(rows)}.",
        "",
        "APPLIED means the behavior is in this tree. A reverse-applies row is the patch text itself. A neither row is the same behavior after later edits, and its evidence line is that behavior. SUPERSEDED means different code now does the job. OBSOLETE means a later decision contradicts the patch. PENDING means the behavior is absent.",
        "",
        "## Counts",
        "",
        "| Verdict | Count |",
        "| --- | ---: |",
    ]
    for name in VERDICT_NAMES:
        lines.append(f"| {name} | {counts.get(name, 0)} |")
    lines.extend([
        "",
        "| Mechanical | Count |",
        "| --- | ---: |",
    ])
    for name in ("reverse-applies", "forward-applies", "neither", "both"):
        lines.append(f"| {name} | {mechanical_counts.get(name, 0)} |")
    if errors:
        lines.extend(["", "## Check", ""])
        for error in errors:
            lines.append(f"- {error}")
    lines.extend([
        "",
        "## Verdicts",
        "",
        "| Patch | Verdict | Mechanical | Evidence | Rationale |",
        "| --- | --- | --- | --- | --- |",
    ])
    for row in rows:
        lines.append(
            "| {patch} | {verdict} | {mechanical} | `{evidence}` | {rationale} |".format(
                patch=cell(row["patch"]),
                verdict=row["verdict"],
                mechanical=row["mechanical"],
                evidence=cell(row["evidence"]),
                rationale=cell(row["rationale"]),
            )
        )
    regressions = [row for row in rows if row["regression"]]
    lines.extend(["", "## Regression cases", ""])
    if not regressions:
        lines.append("No patch in this revision is marked as a regression case.")
    else:
        lines.extend([
            "| Patch | Verdict | Behavior |",
            "| --- | --- | --- |",
        ])
        for row in regressions:
            lines.append(
                f"| {cell(row['patch'])} | {row['verdict']} | {cell(row['regression'])} |"
            )
    lines.extend([
        "",
        "Evidence quotes are checked by `python3 tools/patch_ledger.py --check` and are not copied into this table.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows, apply_state = load_rows()
    errors = problems(rows)
    text = render(rows, apply_state, errors)
    if args.check:
        current = LEDGER.read_text(encoding="utf-8") if LEDGER.is_file() else ""
        if current != text:
            print("patch ledger differs from tools/patch_ledger.py output", file=sys.stderr)
            errors.append("ledger file differs")
        if errors:
            for error in errors:
                print(error, file=sys.stderr)
            return 1
        print(f"ok {len(rows)} verdicts")
        return 0
    LEDGER.write_text(text, encoding="utf-8")
    print(f"wrote {LEDGER} ({len(rows)} verdicts, {len(errors)} check errors)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
