# Step-2 pre-verify against main f79bce30

Comparison base is `f79bce3039e47e0240e82fad70d5053a67045763`. The suites were not re-run on `fafc40fd`. Merge-base of both branches with that main is `247d60a9216307c0e1b15316f2b052ae10d23a6c`. Neither branch was rebased. PR #9 was not merged and its branch was not pushed.

| Tree | SHA | Host | Device shards |
| --- | --- | --- | --- |
| main | `f79bce30` | 1521 tests, 25 failed, 54 errors, 11 skipped, 536.345s | 133/133, 81 green, 52 red |
| PR #9 `cursor/lane-h-postgame-step2-f857` | `6129d8adcf7b8d0f658e9262cc0b32daf946acc8` | 1467 tests, 8 failed, 49 errors, 11 skipped, 448.422s | 89 recorded, then stopped |
| `cursor/lane-k-gap-moves-f857` | `3309449272843100e32cfc2bb075710c6e841d90` | 1466 tests, 19 failed, 52 errors, 11 skipped, 413.937s | not started |

`MallocPoolSize` stayed `16645684`. The H device runner later died with no inodes left (`Errno 28`). Those outputs were deleted only after the scores above were recorded. `ability-compatibility` on H is not a product red: it aborted in 1.9s while writing `outcome.json`.

## Elite Four door lock

On `6129d8ad`, Lorelei, Bruno, and Agatha match pret/pokered `af519899`. `LoreleisRoomDefaultScript`, `BrunosRoomDefaultScript`, and `AgathasRoomDefaultScript` do not check the beat flag. Coord index below 3, or index 3 or 4 after the autowalk flag, prints Don't run away and forces one step up. Entrance coords are `(4,10)`, `(5,10)`, `(4,11)`, `(5,11)`. `ShowOrHideExitBlock` opens only the north block (`lb bc, 0, 2`), and `story.json` `exit_block` is `{x:2,y:0}`. `entranceAction` still returns `dont-run` when the room flag is set, and `EndgameStory.check` still dispatches it.

Lance's `DefaultScript` is `CheckEvent EVENT_BEAT_LANCE / ret nz`. The physical door is `EVENT_LANCES_ROOM_LOCK_DOOR` at `(y=6,x=2)` and `(y=6,x=3)`, matching `entrance_blocks`. Lock coords are `(5,11)` and `(6,11)`. `walk_coord` `(24,16)` is the staircase. Beating Lance does not reopen the south door. `ChampionsRoomDefaultScript` is `ret`. The champion is not in the elite-four entrance loop. `33094492` does not change `endgameStory.lua` or `story.json`.

## Go / no-go

**`6129d8ad` is no-go.** The door lock matches pokered. These reds are green on `f79bce30` and red on this SHA:

| Test | Cause |
| --- | --- |
| `test_lane_e_fly_contract.FlyContractTest.test_fly_visited_cities_stays_under_the_pool` | Embedded `field-travel` scored 2 passed / 1 failed at 12794.4 KiB. Fly itself was ok. `field-travel: expired Surf takes input before held traversal` died at `dev/fieldTravelContracts.lua:367` with `pd_readcompressed inflate failed, out of memory`. |
| `battle-rewards-v1` | 23 passed / 4 failed, heap 12819.3 KiB. `level-up recomputes from EV already allocated before next foe and typed learning` expected one Pokemon object and got another. `HUD holds before vitals through gained message then releases before grew message` and `active second member stays held while first bench member narrates and learns` were `script-cancelled`. `level-up stats box follows the grew line and waits before learning` expected true and got false. |

Host shared 56 failures with main and had 23 failures that are on main only. Device shared 29 reds. Suites red on both, with a different first failure: `brock-mechanics` (H expects `focusEnergy` and gets nil; main expects `DEX TEST wants to battle!` and gets `wants to fight!`) and `early-abilities` (H fails `abilityContracts.lua:308`; main's run timed out).

H device did not run these 41 contracts: whirlwind, move-failure, source-maps, source-events, source-text, scripted-npc, generic-actors, source-map-activation, cerulean-content, cerulean-story, cerulean-scenes, cerulean-routes, tutorial-escort, kanto-scenes, kanto-services, common-abilities, cerulean-ambient-dialogue, entry-abilities, contact-abilities, field-moves, field-world, vermilion-gifts, vermilion-story, daycare, vermilion-preparation, vermilion-ship, field-acquisition, vermilion-abilities, vermilion-catalog, cave-encounters, pickup, grass-cut, vermilion-ambient, battle-presentation, approved-qol, npc-trades, saffron-guards, field-travel, source-encounters, field-gear, celadon-services.

**`33094492` is no-go as a finished step-2 check.** Host branch-only reds: none (71 shared with main, 8 on main only). The device suite was not started, so none of the 133 shards ran. The door-lock behavior is not in this commit.

## Re-run against main 78fc7079

Comparison base is `78fc7079603009b7c60a8cd6a924203d8cf9af3e`. `origin/main` was merged into `cursor/lane-k-qa` and the three landed handoff tests are green: `test_item_use_line_uses_the_player_name`, `test_prize_line_uses_the_player_name`, `test_silph_rival_defeat_uses_the_rival_name`, and `test_item_use_prompt_is_two_lines_inside_the_box`. PR #9 was not merged and `6129d8ad` was not pushed. `MallocPoolSize` stayed `16645684`.

Verified on a clean `78fc7079` worktree:

| Check | Result |
| --- | --- |
| `battle-rewards-v1` | 27 passed / 0 failed, heap 7998.6 KiB |
| `field-travel` | 3 passed / 0 failed, heap 8901.3 KiB |
| `test_fly_visited_cities_stays_under_the_pool` | passed. The embedded suite was 3 passed / 0 failed, heap 8904.0 KiB |

`33094492` device suite finished, 133/133, 81 green / 52 red. Against the `fafc40fd` device run the only suite that is red on this branch and green on that main is `battle-rewards-v1`. `field-travel` passed on `33094492`. Host discover was not re-run on `78fc7079`.

`6129d8ad` `battle-rewards-v1` was re-run read-only: 23 passed / 4 failed, heap 12820.1 KiB. The same four tests fail. The 41 device contracts that the earlier run never finished all ran: 20 green / 21 red. None of those 21 are green on the `fafc40fd` device run. `field-travel` passed in 23.4s, so the earlier Surf inflate failure at `fieldTravelContracts.lua:367` did not reproduce. Eight of the 41 are green here and were red on `fafc40fd`: source-text, scripted-npc, kanto-scenes, field-moves, vermilion-preparation, saffron-guards, field-travel, source-encounters.

### What 6129d8ad still needs

`Source/dev/fieldTravelContracts.lua` already matches `78fc7079`, and the device suite passed. The live branch-only red is the reward contract. `063aed84` ("Correct the four reward expectations to pokered af519899") is on main and not on this SHA. `Source/dev/rewardContracts.lua` still expects the old pages:

| Test | Still expects | Main expects |
| --- | --- | --- |
| `level-up recomputes from EV already allocated before next foe and typed learning` | enemy stays the fainted Pidgey, learning pending, Squirtle has Bubble | enemy is the next foe, learning not pending, no Bubble. Bubble is level 8 (`evos_moves.asm:2003`) |
| `HUD holds before vitals through gained message then releases before grew message` | `" gained "` | `" gained\n"` (`text_2.asm:1211`) |
| `active second member stays held while first bench member narrates and learns` | `"SQUIRTLE gained "` then a learn, then `"CHARMANDER gained "` | `"SQUIRTLE gained\n"`, no learn for either level-7 mon, then `"CHARMANDER gained\n"`. Ember is level 9 (`evos_moves.asm:1990`) |
| `level-up stats box follows the grew line and waits before learning` | learning pending | learning not pending and no queued choice |

`33094492` fails those same four tests for the same stale file. Taking that reward-contract update is what clears `battle-rewards-v1` on both branches.

These other contract assertions also differ from main and are not current reds on `6129d8ad`, because the branch's own data still matches them: `itemContracts.lua` still expects LINK CABLE price 0 (main expects 2100 / sell 1050), `shopContracts.lua` still expects the empty sale list's A press to stay in `browse` (main expects `mode`), and `caveEncounterContracts.lua` still builds the unbound cave with `Zone.fromMapDefinition` instead of `PewterWorld.isolated` plus the retained-map release.

## Go / no-go on 78fc7079

**`6129d8ad` is no-go.** Do not merge it. The door lock is unchanged because the SHA did not move. Branch-only red: `battle-rewards-v1`, 23 passed / 4 failed, the four rows above. `field-travel` is green. The 41 unfinished contracts are now scored, with no further branch-only reds against the `fafc40fd` device run.

**`33094492` is no-go.** Device branch-only red: `battle-rewards-v1`, the same four stale expectations. The other 52 device reds are also red on `fafc40fd`. `field-travel` passed. Host discover against `78fc7079` was not run.

## G notes on main ed554056

`origin/main` was `ed5540560514aed7256ed3c31cae243191e9bb34` ("Compare Town Map pixels to the approved Bayer shades"). It was merged into `cursor/lane-k-qa`. The pre-verify used a clean worktree of that SHA and a second worktree with both notes applied. `git apply --check` (no `--3way`) passed for each note on the clean tree, and the defeat note still applied after the item note. `MallocPoolSize` stayed `16645684`. PR #9 was not touched.

G is `cursor/lane-g-front-end` at `87fbab9e621bd7c0842374cc5c697dc1e6aa937b`.

### Red before, green after

On clean `ed554056`, with G's tests present and the patches not applied, 4 failed and 2 passed:

| Test | Red |
| --- | --- |
| `test_a_long_item_wraps_the_item_name_not_an_on_mon_row` | `['ASH used FULL\nRESTORE on MEWTWO!']` != `['ASH used FULL\nRESTORE!']` |
| `test_potion_is_player_used_item_with_no_on_mon_row` | `['ASH used POTION\non MEWTWO!']` != `['ASH used POTION!']` |
| `test_x_item_follow_up_is_the_rose_text_and_medicine_adds_no_invented_row` | the X-item branch still says `on ` the mon, and the rose line has no newline |
| `test_rival_and_ordinary_trainer_put_the_name_on_row_16` | `('ASH defeated GARY!', '')` != `('ASH defeated', 'GARY!')` |

`test_note_cites_the_pokered_follow_ups_and_does_not_touch_the_pool` and `test_note_splits_the_rows_and_does_not_touch_the_pool` passed before apply. After both patches, all 6 passed.

### Host and the two contracts

| Tree | Host | battle-rewards-v1 | field-travel |
| --- | --- | --- | --- |
| clean `ed554056` | 1555 tests, 33 failed, 52 errors, 11 skipped | 27 passed / 0 failed, heap 8042.0 KiB | 3 passed / 0 failed, heap 8979.9 KiB |
| both notes applied | 1561 tests, 34 failed, 52 errors, 11 skipped | 27 passed / 0 failed, heap 8041.3 KiB | 3 passed / 0 failed, heap 8979.9 KiB |

The six extra host tests are G's. They passed. Contracts have no new reds.

The one new host red is `test_coverage_matrix.CurrentMatrixTests.test_complete_source_indices_without_completion_promotion`: `matrix stale: Source fingerprint differs; regenerate/review, never relabel evidence`. `fingerprint()` hashes every file under `Source/`. Each note edits `Source/battle/battle.lua`, so each note alone trips it, and the stacked tree trips it once. `docs/validation/coverage-current.json` was not regenerated.

Shared reds whose first line differs, not counted as new: `test_every_visited_city_can_fly` (main: `not enough memory` at Cerulean; patched: ready handshake timed out at Celadon), `test_retriggers_stay_near_the_first_heap` (same heap-growth assertion, different KiB), `test_thirty_pallet_center_trips_grow_under_eight_kib` (same timeout), `test_stats_page_draws_type1` (same `import` nil, different tree path), and `RuntimeCoverageTests` (same missing move cache, different tree path).

### Go / no-go

**`lane-e-battle-item-use-text` is no-go.** Apply-check passes. The three item tests are red before and green after. The only new red against `ed554056` is the coverage-matrix fingerprint.

**`lane-e-trainer-defeated-text` is no-go.** Apply-check passes, including after the item note. The row-16 test is red before and green after. The only new red is the same fingerprint. The note also updates `test_lane_e_battle_win_text.py`, `test_lane_e_rival_defeat_name.py`, and `test_lane_e_trainer_victory_text.py`; those stayed green.

Landing either note needs a regenerated `coverage-current.json` snapshot in the same change, or this host test stays red.

After those suites, `origin/main` moved to `352473af4fd2fdf2c490f2298c41761875873003` ("Nest the coverage snapshot after the Vermilion scene fixture keep"). That commit keeps two Vermilion contract fixtures and refreshes the coverage snapshot. It was merged after the suite. Both notes still pass `git apply --check` on it. The clean tree passes `test_complete_source_indices_without_completion_promotion`. Applying either note alone fails that same test with `matrix stale: Source fingerprint differs`. The contract scores above were not re-run on `352473af`; the notes do not touch reward or field-travel code.
