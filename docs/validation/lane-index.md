# Lane index

Base `b456876fe9072c62ffa2ff7d71d03d6419543067`. `integration/finish-game` and `main` both point at that commit. This file harvests open pull requests 5, 6, 7, 8, and 10, and the branches `cursor/lane-b-south-loop`, `cursor/lane-h-postgame`, `cursor/lane-i-device-perf`, `cursor/lane-j-squirtle`, `cursor/lane-k-qa`, `cursor/lane-g-front-end`, and `cursor/lane-f-audio`. It does not merge them.

Three-dot `Source/` diffs against `origin/main` are empty for lanes B, H, I, J, K, and G. Lane F is the Source exception. Save hashes are in `docs/validation/saves-index.json`. Open defects are in `docs/validation/defect-register.md`.

## Pull request 5

Head `cursor/lane-h-postgame`. 112 files. The three-dot Source diff is empty. The branch adds the Cerulean inflate repro, Hall photo and dex notes, and these notes that are absent from the 146 patches on this base:

- `tools/notes/lane-e-route8-forced-switch.patch` with `tools/tests/test_lane_e_route8_forced_switch.py`
- `tools/notes/lane-e-name-rater-bounds.patch`
- `tools/notes/lane-e-cerulean-city-inflate.patch`
- `tools/notes/lane-e-mewtwo-uninstalled.patch`
- `tools/notes/lane-e-mew-gift-dispatch.patch`
- `tools/notes/lane-e-link-cable.patch`
- `tools/notes/lane-e-hof-dex-rating.patch`
- `tools/notes/lane-e-hof-postgame-import.patch`
- `tools/notes/lane-e-departed-tile-registry.patch`

`docs/validation/lane-h-cerulean-inflate-repro.md` records session `181de250`. City entry of `kanto_cerulean_city` succeeds. The next step takes warp `pokered:CERULEAN_CITY:warps:7` into `CERULEAN_CAVE_1F` and the harness reports `pd_readcompressed inflate failed, out of memory`. Owner for that repro is M1-RESIDENCY.

`tools/generate_hall_continue_fixture.py` builds a Hall continue fixture. That fixture is a constructed start. The earned Charmander postgame walk is on pull request 6.

Merge would add red tests and media. Harvest the notes. Leave the pull request unmerged.

## Pull request 6

Head `cursor/lane-g-front-end`. The three-dot Source diff is empty. Unique docs:

- `docs/validation/lane-g-ui-unreviewed.md` lists Pokédex list and entry, party list, actions, and stats, bag, trainer card, save, Bill's PC, evolution announce, battle move list, battle bag, battle party, and the mart. The mart row says it was rechecked. The last section is still not captured.
- `docs/validation/lane-g-hall-of-fame.md` lists Hall mon shots, the player card, credits, and THE END.
- `docs/validation/lane-g-visual-audit.md`.

Notes on this branch that are absent from the 146:

`lane-e-battle-hud`, `lane-e-battle-intro-text`, `lane-e-battle-sprite-order`, `lane-e-credits-fidelity`, `lane-e-enemy-platform-shift`, `lane-e-hall-of-fame-fidelity`, `lane-e-pallet-actors`, `lane-e-pallet-cutover`, `lane-e-silph-9f-panel`, `lane-e-sprite-mask`, `lane-e-ui-fidelity`.

`artifacts/lane-g-charmander-postgame/PROGRESS.md` records two Simulator passes with real button presses and no Source edits. After `b456876f`, Continue opens the sequence 513 save, the Cerulean Cave door enters `CERULEAN_CAVE_1F` at `(24, 17)`, and a later save at B1F `(27, 13)` reloads with Mewtwo still in party slot 5. `EVENT_BEAT_MEWTWO` was already set. That pass does not include a catch. The earlier frames in that folder were a Hall fixture. The progress note says those bytes were replaced.

Owner for the unreviewed party, status, and summary rows is M1-PARTY-A. Battle presentation rows belong to M1-BATUI. The Silph 9F panel belongs to M2-B. Hall and credits rows belong to M1-HALL.

## Pull request 7

Head `cursor/lane-g-fidelity-sweep-f857`. 33 files. Five of them are patches already in `tools/notes` on this base (`party-fidelity`, `save-fidelity`, `screen-font-grid`, `status-fidelity`, `trainer-fidelity`) plus `tools/tests/test_lane_e_fidelity_sweep.py` and `tools/tests/test_lane_e_screen_font_grid.py`. The rest are PNG frames under `artifacts/lane-g/`. The sweep test reads stored images. A passing run does not show that the Simulator drew those screens. Leave the frames out of git.

## Pull request 8

Head `cursor/lane-e-batch1-f857`. The pull request file list has 54 paths. Blob comparison with `origin/main` at this base: 33 paths are identical and 21 still differ.

The 21 that still differ:

- `Source/battle/battle.lua`
- `Source/battle/battleScene.lua`
- `Source/battle/moves.lua`
- `Source/dev/caveEncounterContracts.lua`
- `Source/dev/ceruleanJourney.json`
- `Source/dev/harness.lua`
- `Source/dev/vermilionJourney.json`
- `Source/game/endgameStory.lua`
- `Source/game/eventState.lua`
- `Source/game/gbFont.lua`
- `Source/game/overworldState.lua`
- `Source/game/partyState.lua`
- `Source/game/pewterWorld.lua`
- `Source/ui/dialog.lua`
- `Source/world/sourceMapProvider.lua`
- `docs/validation/coverage-current.json`
- `tools/notes/lane-e-battle-back-pic.patch`
- `tools/notes/lane-e-pokemon-accent.patch`
- `tools/notes/lane-e-status-fidelity.patch`
- `tools/tests/test_lane_d_endgame.py`
- `tools/tests/test_lane_e_battle_review.py`

A two-dot diff of the branch tip against main is hundreds of paths because the branch is behind and would delete audio files main already has. Treat the pull request as a stale rehearsal. The semantic fate of the three notes above is in the patch ledger, because those notes are part of the 146.

## Pull request 10

Head `cursor/lane-f-audio-bc80-f857`. The parent branch `cursor/lane-f-audio` has a three-dot Source diff of 533 files (459 added, 74 modified). Files present there and used by the audio lanes, and absent as the same paths on this base, include:

- `Source/audio/shape.lua`
- `tools/audio/host_render.py`
- `tools/audio/host_engine.lua`
- `tools/audio/scores.py`, `cries.py`, `events.py`, and their manifests

`docs/validation/lane-f-sound-audit.md` on `cursor/lane-f-audio` lists four mismatches and names a patch and a test for each. On this base, those behaviors already have different code:

- Badge cue `Source/audio/events.lua:313` maps `badge` to `SFX_GET_ITEM_1`. Boulder and Earth badge receipts point at `badge` in `Source/audio/fieldReceipts.lua`.
- `Source/game/kantoAudio.lua:513` reads `healing.healCount`.
- `Source/game/pokedexState.lua:70` calls `KantoAudio.playCry`.
- `Source/game/story.lua:470` calls `KantoAudio.playCry` for a script step that carries `step.cry`.

The patch ledger decides whether the four audio patches are superseded. Merging pull request 10 would delete newer files on main. Port `shape.lua`, `host_render.py`, and `host_engine.lua` in M1-AUD-DATA. No clip in these notes is an audible check. Audible acceptance stays with M3-DEV.

## Lane B

Branch `cursor/lane-b-south-loop`. No Source diff. Unique tool: `tools/lane_b_harness.py` (W0-5). Extra notes absent from the 146: `lane-a-cinnabar-trainer-delay`, `lane-a-surf-door`, `lane-a-surf-edge`, `lane-d-route22-second-rival`.

`docs/validation/lane-b-progress.md` records the Seafoam and Secret Key walks. The save files named there are not in the git tree. The hashes are copied into `saves-index.json`.

- Articuno loss, sequence 95, B4F fight ended `defeat`, `EVENT_BEAT_ARTICUNO` clear, Fuchsia checkpoint. sha256 `23cfd552d5ea417bed486d8865028321b44b5cf6dd29fd99329b6b6f52f380a6`. Lines 686-704.
- Articuno win, sequence 111, `EVENT_BEAT_ARTICUNO` set, B4F `(6, 2)`. sha256 `e4c875f2ecdb43ea26c8ba7f6198018c2f4d30a0236f3c0cb498abdbae3896b3`. Lines 726-732.
- Secret Key pickup, sequence 116, Mansion B1F `(5, 12)`, `secretKey` quantity 1. sha256 `4f6fd08ff627fab3a0f42cecbad28ec64d8d9c21c0433ef39a4a4c7b4304dc59`. Lines 788-811.

Line 1109 says SECRET KEY does not revive in battle. The progress note says `test_no_key_item_is_usable_in_battle` passed. That battle refusal stays. The definition still has effect `unsupported` at `Source/data/items.lua` (`secretKey`, numeric id 43). Field use is an M1-ITEM question. Battle use of a key item is the passing test.

Owner for the Seafoam route is M2-C1. Owner for the Secret Key route is M2-C2.

## Lane H

`cursor/lane-h-postgame` is the head of pull request 5. The same findings apply. `artifacts/lane-h/*.json` files on that branch are checksummed save slots. Their sha256 values are in `saves-index.json`. Sequence 30 is the Route 8 approach save (`ae7b1fa650c5e626d5cc902c116f4937f92e9d226b99f6af3893545177305a9b`). Sequences 40 and 41 are the pre-Mewtwo slots.

## Lane I

Branch `cursor/lane-i-device-perf`. No Source diff. Journey drivers that differ from main: `tools/harness/brock_journey.py`, `cerulean_journey.py`, `journeys.py`, `parcel_journey.py`. W0-5 harvests those drivers. This lane does not copy them.

`docs/validation/lane-i-progress.md` is 100 lines. Two recorded Champion continues matter for the rematch regression.

- Line 98. Session `26f14ae1e07944bc9160886443d0718b` on `00ca7a82` pressed Continue on sequence 509 in Lance's room `(6, 2)` and beat BLUE. The Hall save is sequence 512, sha256 `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282`. Elite Four beat and autowalk flags and `EVENT_LANCES_ROOM_LOCK_DOOR` are clear. `EVENT_GOT_MEW` and `EVENT_BEAT_MEWTWO` are set. Party includes Mew level 5 and Mewtwo level 70. Sequence 511, sha256 `957dba2dcf3f75e082de234ef48259c9db45604571cd1a5a7d0e4fa782fdeaa9`, is still Lance's room.
- Line 100. A second session on `b50631e3`, with `b456876f` as an ancestor, repeated that Continue. The replacement sequence 512 is sha256 `5db9013a99368a88711f15ad5d318babecc99def062600054ea59bb1354b95a9` (28656 bytes) and is not the blob stored at `artifacts/lane-i/charmander-seq512-adventure.b.json`. The stored blob matches the line 98 hash and is 28655 bytes. Sequence 511 for this session is sha256 `2b6b5f525bb08454277a838e0a0754cf2cdc4a5969df9d7da21347ee35cb8771`.

Commit `a968d48f` is on this branch and is not an ancestor of `b456876f`. It only changes `tools/tests/test_lane_i_charmander.py`. The message says Mewtwo was caught, the walker stopped because the ended-phase kind did not match, and the catch did not reach a save. The sequence 512 blob is a later save that already holds Mewtwo. Owner for the Mewtwo route is M2-E. Owner for the rematch route is M1-LEAGUE.

Line 100 also says `tools/tests/test_lane_e_cerulean_content_pin.py` fails and names `tools/notes/lane-e-cerulean-content-pin.patch`, which is not one of the 146. The same paragraph says the credits clip and the Hall slide stay open. Those two defects are verified on this base in the defect register.

Line 96 records Counter and effect-message failures against patches that are in the 146. `Source/battle/moveSupport.lua:68` now sets `MoveSupport.handlers.counter` to `engine-dsl`. The patch ledger classifies `lane-e-counter.patch` and `lane-e-effect-message-order.patch`.

## Lane J

Branch `cursor/lane-j-squirtle`. No Source diff. `docs/validation/lane-j-progress.md:79` says Continue refused sequence 1337 in Lorelei's room with `The save could not be opened` after her autowalk left the actor at `(6, 2)`. The file `artifacts/lane-j/saves/lorelei-1337/adventure.a.json` is sequence 1337, 25971 bytes, sha256 `e5d213ac71d7ce9ad42bc4b5990f1e60adbcde2d837ad6c2468a5042ba578396`. `artifacts/lane-j/saves/route6-bird/adventure.a.json` and `adventure.b.json` are the same bytes, sequence 1336, sha256 `d1e7432a5140fcf9d6a4ae9c6b7e7710598f87cdf7342f81a98d190b75a782ad`. Owner is M1-SAVE-A. This lane did not run Continue.

## Lane K

Branch `cursor/lane-k-qa`. No Source diff. Notes and tests absent from this base, and used by the defect register:

- `tools/notes/lane-e-credits-hishida.md` and `.patch`, test `CreditsHishidaTests.test_tatsuya_hishida_renders_inside_the_screen`
- `tools/notes/lane-e-hall-slide.md` and `.patch`, test `HallSlideTests.test_slide_in_has_no_partial_slice`
- `tools/notes/lane-e-name-rater-rename.patch`, test `NameRaterRenameTests.test_how_about_it_yes_accepts_the_nickname`

`docs/validation/lane-k-inherited-reds.md` records catalog memory on commit `247d60a9`. The contracts command scored `battle-rewards-v1` at 21 passed and 6 failed, then died in the next suite. `MallocPoolSize` stayed `16645684`. This lane did not re-run that Simulator command. Owner for a re-run is M1-HARNESS.

## Lane G

`cursor/lane-g-front-end` is pull request 6. `cursor/lane-g-fidelity-sweep-f857` is pull request 7.

## Lane F

`cursor/lane-f-audio` holds `docs/validation/lane-f-progress.md`, `lane-f-coverage.md`, and `lane-f-sound-audit.md`. `cursor/lane-f-audio-bc80-f857` is pull request 10. Unique audio code is listed under that pull request. `docs/validation/lane-f-progress.md` has sections for host render, sound gaps, credits audio, and the budget against main `61a70ffe`. No section records a listened result.

## Recorded routes to replay

| Route | Owner | Where it is recorded | Save |
| --- | --- | --- | --- |
| Seafoam, Articuno loss | M2-C1 | `lane-b-progress.md:686` | sequence 95, sha256 `23cfd552d5ea417bed486d8865028321b44b5cf6dd29fd99329b6b6f52f380a6` |
| Seafoam, Articuno win | M2-C1 | `lane-b-progress.md:726` | sequence 111, sha256 `e4c875f2ecdb43ea26c8ba7f6198018c2f4d30a0236f3c0cb498abdbae3896b3` |
| Secret Key pickup | M2-C2 | `lane-b-progress.md:788` | sequence 116, sha256 `4f6fd08ff627fab3a0f42cecbad28ec64d8d9c21c0433ef39a4a4c7b4304dc59` |
| Mewtwo in the party | M2-E | `lane-i-progress.md:98`, blob on `cursor/lane-i-device-perf` | sequence 512, sha256 `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282` |
| League rematch | M1-LEAGUE | `lane-i-progress.md:98` and `:100` | sequence 509 Continue, then the two sequence 512 hashes above and `5db9013a99368a88711f15ad5d318babecc99def062600054ea59bb1354b95a9` |

None of these routes was replayed on this base.
