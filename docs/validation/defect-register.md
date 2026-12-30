# Defect register

Base `b456876fe9072c62ffa2ff7d71d03d6419543067`. Each row has an owner lane, a failing check, a fixing commit when one exists, and the acceptance state. This lane did not edit `Source/` and did not re-run the Simulator. A row whose check is a test on another branch was confirmed by reading the cited line on this base. Routes at the bottom are regression cases, recorded on lane branches and not replayed here.

## Open defects

| Id | Owner | Failing check | Fixing commit | Independent acceptance | Evidence |
| --- | --- | --- | --- | --- | --- |
| route8-shift-cancel | M1-BATUI | `Route8ShiftPartyCancelTests.test_cancel_sends_the_foe_before_the_question_can_reopen` on `cursor/lane-h-postgame` (`tools/tests/test_lane_e_route8_forced_switch.py`). Cancel during a forced shift clears `shiftSeen` and calls `updateShiftMenu`. | none on this base | not accepted | `Source/battle/battleScene.lua:199` |
| name-rater-rename | M1-FRONT | `NameRaterRenameTests.test_how_about_it_yes_accepts_the_nickname` on `cursor/lane-k-qa`. `NameRater.rename` returns without writing when `phase` is not `what`. `NameRater.present` asks "How about it?" and then calls `rename` without `NameRater.answer`. | none on this base | not accepted | `Source/game/namingState.lua:347` |
| credits-hishida | M1-HALL | `CreditsHishidaTests.test_tatsuya_hishida_renders_inside_the_screen` on `cursor/lane-k-qa`. `CREDIT_COLUMN` has no `TATSUYA HISHIDA` entry, so `creditsLine` uses column 9. | none on this base | not accepted | `Source/game/creditsDraw.lua:371` |
| hall-slide | M1-HALL | `HallSlideTests.test_slide_in_has_no_partial_slice` on `cursor/lane-k-qa`. `hallPicOrigin` subtracts 256 when a 56px sprite straddles the screen edge. | none on this base | not accepted | `Source/game/endgameStory.lua:337` |
| lorelei-1337 | M1-SAVE-A | Continue refused sequence 1337 with `The save could not be opened` after Lorelei's autowalk left the actor at `(6, 2)`. Recorded at `docs/validation/lane-j-progress.md:79` on `cursor/lane-j-squirtle`. This lane did not run Continue. | none on this base | not accepted | save sha256 `e5d213ac71d7ce9ad42bc4b5990f1e60adbcde2d837ad6c2468a5042ba578396` |
| cerulean-door-inflate | M1-RESIDENCY | Harness error `pd_readcompressed inflate failed, out of memory` on the Cerulean City door into `CERULEAN_CAVE_1F` after city entry succeeded. `docs/validation/lane-h-cerulean-inflate-repro.md` on pull request 5. | none on this base | not accepted. A later Charmander walk entered the cave from an earned save after this base. That walk is a different session. | repro doc, door warp `pokered:CERULEAN_CITY:warps:7` |
| oak-pc | M1-PC-DEX | `PCState:top` offers `PROF.OAK'S PC` and the other branch shows `That PC service is not available yet.` | none on this base | not accepted | `Source/game/pcState.lua:59` |
| guard-spec-dire-hit | M1-ITEM | `Battle:useItem` leaves Guard Spec. and Dire Hit unsupported. Celadon Mart 5F sells both. | none on this base | not accepted | `Source/battle/battle.lua:2250`, `Source/data/items.lua:47`, `Source/data/items.lua:142` |
| item-effects-unsupported | M1-ITEM | 94 of 125 item definitions in `Source/data/items.lua` set `effect` to `unsupported`. Counted on this base. | none on this base | not accepted | `Source/data/items.lua` |
| sky-attack | M1-MOVE-BEHAVIOR | Sky Attack charge exists and the mechanics inventory still records verdict `unimplemented`. | none | not accepted | `Source/battle/battle.lua:1516`, `Source/battle/conditions.lua:660` |
| device-latency-2026-11-08 | M3-LAT | `docs/validation/progress.md:1797` records hardware build `634097fd` with `boot_accepted` false and `device_gate_passed` false. Title 13239 ms, Continue 2633 ms, Save 3434 ms, door 3990 ms, battle start 24 ms, heap peak 6270.05 KiB. | none | not accepted. This lane did not flash a device. | `docs/validation/progress.md:1797` |
| catalog-memory-247d60a9 | M1-HARNESS | On `247d60a9`, the contracts command scored `battle-rewards-v1` at 21 passed and 6 failed, then died in the next suite. `docs/validation/lane-k-inherited-reds.md` on `cursor/lane-k-qa`. | none recorded | not accepted. This lane did not re-run the Simulator. | `docs/validation/lane-k-inherited-reds.md:7` |
| mewtwo-catch-diagnostic | M2-E | `a968d48f` says the Charmander walker stopped because the ended-phase kind did not match, so a Master Ball catch did not reach a save. The commit is not an ancestor of this base. It edits `tools/tests/test_lane_i_charmander.py` only. | `a968d48f` on `cursor/lane-i-device-perf` only | not accepted on this base | commit `a968d48f` |

## Closed defects

| Id | Owner | Failing check | Fixing commit | Independent acceptance | Evidence |
| --- | --- | --- | --- | --- | --- |
| kanto-provenance | W0-4c | `kanto_declarations` no longer fails. `make compile` exits 0 on `323247d27b179a59ea7a3980e4ce6204c9a9868c`. | `323247d27b179a59ea7a3980e4ce6204c9a9868c` | accepted by `make compile` | `tools/generate_region_registrations.py:110` |
| overgrow | M1-ABILITY | Ability 65 Overgrow no longer fails. `handlers[65]` raises a matching attack at or below 1/3 HP by 1.5x (90 to 135). | `1c40818cce099f8c4463ba5073b95cc1fafb4502` | not accepted | `Source/battle/effects.lua:25` |
| light-ball | M1-HELD | Light Ball held effect no longer fails as partial. `BattleEffects:attackStat` calls `PickupHeld.attack`, which follows the party species. | `05370126bbe583778389a14181cb20b32191a2c3` | not accepted | `Source/battle/effects.lua:534`, `tools/tests/test_endgame_abilities.py:148` |

## Counts by owner

| Owner | Defects |
| --- | ---: |
| M1-BATUI | 1 |
| M1-FRONT | 1 |
| M1-HALL | 2 |
| M1-SAVE-A | 1 |
| M1-RESIDENCY | 1 |
| M1-PC-DEX | 1 |
| M1-ITEM | 2 |
| M1-HARNESS | 1 |
| M1-MOVE-BEHAVIOR | 1 |
| M2-E | 1 |
| M3-LAT | 1 |

13 defects.

## Regression cases

These walks are already recorded. Replay them on the release candidate. They are not new failures by themselves.

| Route | Owner | Failing check if the replay breaks | Fixing commit | Independent acceptance | Save |
| --- | --- | --- | --- | --- | --- |
| Seafoam, Articuno loss | M2-C1 | Party blacks out, `EVENT_BEAT_ARTICUNO` stays clear, Continue returns to the Fuchsia checkpoint. `lane-b-progress.md:686`. | none required for the recording | recorded on `cursor/lane-b-south-loop`, not replayed here | sequence 95, sha256 `23cfd552d5ea417bed486d8865028321b44b5cf6dd29fd99329b6b6f52f380a6` |
| Seafoam, Articuno win | M2-C1 | Articuno reaches 0 HP and `EVENT_BEAT_ARTICUNO` is set. `lane-b-progress.md:726`. | none required for the recording | recorded on `cursor/lane-b-south-loop`, not replayed here | sequence 111, sha256 `e4c875f2ecdb43ea26c8ba7f6198018c2f4d30a0236f3c0cb498abdbae3896b3` |
| Secret Key pickup | M2-C2 | A on Mansion B1F `(5, 13)` grants `secretKey` quantity 1. `lane-b-progress.md:803`. | none required for the recording | recorded on `cursor/lane-b-south-loop`, not replayed here | sequence 116, sha256 `4f6fd08ff627fab3a0f42cecbad28ec64d8d9c21c0433ef39a4a4c7b4304dc59` |
| Mewtwo in the party | M2-E | Sequence 512 holds a level 70 Mewtwo and `EVENT_BEAT_MEWTWO`. `lane-i-progress.md:98`. | catch diagnostic commit `a968d48f` is on lane I only | blob hashed from `cursor/lane-i-device-perf`, not replayed here | sha256 `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282` |
| League rematch | M1-LEAGUE | Continue on sequence 509 in Lance's room, beat BLUE, Elite Four flags clear, Hall save keeps two different sequence 512 parties. `lane-i-progress.md:98` and `:100`. | none on this base | recorded on `cursor/lane-i-device-perf`, not replayed here | sequence 512 hashes `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282` and `5db9013a99368a88711f15ad5d318babecc99def062600054ea59bb1354b95a9` |
