# Baseline b456876f

This is the untouched `b456876fe9072c62ffa2ff7d71d03d6419543067` tree, run from a separate worktree.
The class runner and the discovered suite gate live on this branch and were pointed at that worktree.
Playdate SDK 3.1.2, `DISPLAY=:99`, one Simulator, canonical lock.
No physical Playdate was attached. The device rows are the contract suites, executed in the Simulator.

## Counts

| Class | Pass | Fail | Error | Skip | Timeout |
|---|---:|---:|---:|---:|---:|
| pure-host | 1471 | 42 | 101 | 7 | 0 |
| sdk-compile | 5 | 1 | 7 | 0 | 0 |
| simulator | 4 | 11 | 1 | 0 | 1 |
| device | 63 | 5 | 0 | 0 | 62 |

The counts include three command rows: `command:test-harness` in pure-host, `command:make-compile` in sdk-compile, and `command:harness-smoke` in simulator.
Without those commands the method and suite counts are the class rows below.
- pure-host: 1620 (1470 pass, 101 error, 42 fail, 7 skip)
- sdk-compile: 12 (7 error, 5 pass)
- simulator: 16 (11 fail, 4 pass, 1 error)
- device: 130 (63 pass, 62 timeout, 5 fail)
Python tests in the device class: 0. The device rows are the 130 contract suites.
Full identities, outcomes, and the first line of each failure are in `baseline-b456876f.json`.

## Commands

`make compile` failed: `transform dependency changed: world/sourceMaps.lua`. That provenance pin is the W0-4c failure, left as recorded.
`make test-harness` ran 57 tests and exited 0, with 5 skips.
`make harness-smoke` timed out on the ready handshake. The boot trace had entered `state.title` and `initialize` had not finished. That is the title-boot stall. W0-0 fixes the smoke scenario by starting from a fixture. This baseline does not include that fix.

## Simulator tests

| Test | Outcome | Seconds | Reason |
|---|---|---:|---|
| test_mid_slide_frames_have_no_hud_and_no_starter | fail | 102.747 | AssertionError: 0 not greater than or equal to 8 : ready handshake timed out |
| test_cave_encounters_fit | fail | 32.753 | AssertionError: False is not true : {"error": "ready handshake timed out", "failed": null, "heap_kib": null, "ok": false, "passed": null, "returncode": 1, "root": "/tmp/baseline-b456876f"} |
| test_cerulean_cave_warp_stays_under_budget | fail | 132.743 | AssertionError: False is not true : {"error": "ready handshake timed out", "heaps": {}, "ok": false, "peaks": {}, "returncode": 1} |
| test_live_viridian_switch_stays_under_budget | fail | 132.739 | AssertionError: False is not true : {"error": "ready handshake timed out", "heaps": {}, "missing": ["map.CeruleanCity.zone.end", "map.CeladonCity.zone.end", "map.SaffronCity.zone.end", "map.LavenderTown.zone.end", "map.FuchsiaCity.zone.end"], "ok": false, "peaks": {}, "returncode": 1} |
| test_return_to_the_center_stays_within_96_kib | pass | 19.39 |  |
| test_fly_visited_cities_stays_under_the_pool | fail | 102.708 | AssertionError: False is not true : {"error": "ready handshake timed out", "fly": null, "ok": false, "progress": {}, "returncode": 1} |
| test_every_visited_city_can_fly | fail | 132.876 | AssertionError: False is not true : {"error": "ready handshake timed out", "heap_kib": null, "ok": false, "origin": "kanto_viridian_city", "peak_kib": null, "returncode": 1, "x": null, "y": null, "zone": null, "zone_id": null} |
| test_viridian_fly_to_fuchsia_stays_under_budget | fail | 135.125 | AssertionError: False is not true : {"error": "ready handshake timed out", "heap_kib": null, "ok": false, "origin": "kanto_viridian_city", "peak_kib": null, "returncode": 1, "x": null, "y": null, "zone": null, "zone_id": null} |
| test_cerulean_command_snapshots_return | fail | 102.763 | AssertionError: False is not true : {"error": "ready handshake timed out", "heartbeat_tick": null, "ok": false, "returncode": 1, "status": null, "zone": null} |
| test_nonfinal_command_snapshot_has_a_player | pass | 18.358 |  |
| test_hall_continue_matches_pallet_and_walks_four | fail | 193.067 | AssertionError: 1 != 0 : ready handshake timed out |
| test_boot_opens_party_status_and_trainer_card | pass | 20.854 |  |
| test_thirty_pallet_center_trips_grow_under_eight_kib | fail | 192.798 | AssertionError: False is not true : {"ok": false, "error": "ready handshake timed out", "begins": [], "profiles_max": null, "returncode": 1} |
| test_retriggers_stay_near_the_first_heap | error | 242.678 | tools.harness.protocol.ProtocolError: ready handshake timed out |
| test_walk_buy_and_evolve_kadabra_before_the_elite_four | pass | 21.658 |  |
| test_oak_grass_door_stays_under_the_guard | fail | 0.001 | AssertionError: 'ShowElist=0' != 'MallocPoolSize=16645684' |

11 simulator results are ready-handshake timeouts raised by the test itself.
The battle-intro log still on disk showed `dev/catalog.lua:177: not enough memory` before that deadline.
The door-budget test failed before launch: the first line of `Playdate Simulator.ini` was `ShowElist=0`, and the untouched test requires that line to be `MallocPoolSize=16645684`.

## Contract suites

Discovered registrations, including `postgame-statics`. Catalog exporters were not part of this run.

| Suite | Outcome | Seconds | Reason |
|---|---|---:|---|
| learnsets | pass | 18.3 |  |
| collections | pass | 18.1 |  |
| learning | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| persistence | pass | 20.3 |  |
| combat | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| rng-persistence | pass | 18.7 |  |
| world | pass | 19.7 |  |
| growth | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| items | pass | 18.4 |  |
| session | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| capture | pass | 18.4 |  |
| viridian-slice | pass | 19.9 |  |
| session-bridge | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| party-battle | pass | 18.3 |  |
| shop | pass | 18.2 |  |
| capture-animation | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| traversal | pass | 19.1 |  |
| event-ui | pass | 26.4 |  |
| event-catalog | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| pokedex | pass | 18.9 |  |
| early-combat | pass | 18.8 |  |
| runtime-art | pass | 18.7 |  |
| pc-ui | pass | 22.1 |  |
| evolution | pass | 20.6 |  |
| healing-composition | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| trainerContracts | pass | 18.3 |  |
| pewterProviderContracts | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| pewterInstallContracts | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| eventReceiptContracts | pass | 18.7 |  |
| battleLearningContracts | pass | 19.4 |  |
| battleLearningEvolutionContracts | pass | 18.0 |  |
| battle-items | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| native-condition-witness | pass | 18.3 |  |
| condition-checkpoints-v1 | pass | 18.2 |  |
| battle-rewards-v1 | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| individual-stats-v1 | pass | 18.4 |  |
| specimenContracts | pass | 19.3 |  |
| specimenTrainerContracts | pass | 18.3 |  |
| specimen-ownership | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| strength-boulder | fail | 25.7 | runtime error: dev/harness.lua:559: runtime contracts failed: strength-boulder: real Warden boulder reserves eight frames, cancels, persists through codec and resets on fresh entry => dev/contracts.lua:476: dev/vermilionStoryFixture.lua:61: not enough memory |
| npcMotionContracts | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| npcMotionLegacyContracts | fail | 25.5 | runtime error: dev/harness.lua:559: runtime contracts failed: npcMotionLegacyContracts: old1 trainer-home Continue chooses nearest pinned approach cell with no RNG or owner changes => dev/contracts.lua:476: dev/npcMotionLegacyContracts.lua:15: not enough memory / npcMotionLegacyContracts: full actor |
| worldViewRollbackContracts | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| held-items | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| held-lifecycle | pass | 18.2 |  |
| early-abilities | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| ability-compatibility | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| brock-mechanics | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| brock-move-batch01 | pass | 18.6 |  |
| brock-move-batch01-errata | pass | 18.5 |  |
| bide | pass | 18.2 |  |
| specimen-sex-light-ball | pass | 18.6 |  |
| teaching | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| bide-teaching | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| brock-field-items | fail | 27.4 | runtime error: dev/harness.lua:559: runtime contracts failed: brock-field-items: actual post-build failure restores source position/actors, retained bag and sprite membership without charge => dev/contracts.lua:476: dev/fieldItemContracts.lua:118: assertion failed! |
| sex-abilities | pass | 18.4 |  |
| own-tempo | pass | 18.2 |  |
| charge-lock | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| hm-battle | pass | 17.9 |  |
| charge-own-tempo | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| basepower-order | pass | 18.4 |  |
| rain | pass | 18.5 |  |
| worry-seed | pass | 18.5 |  |
| brock-integration | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| protect | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| sides | pass | 19.5 |  |
| stage-reset | timeout | 103.5 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| earned-b-moves | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| self-ko-moves | pass | 18.3 |  |
| substitute-seams | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| substitute | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| roost | pass | 17.8 |  |
| roost-predicates | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| poison-fang | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| secondaries | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| title-recovery-probe | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| title-recovery | pass | 19.2 |  |
| title-archive-safety | pass | 18.1 |  |
| cerulean-catalog | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| comprehensive-catalog | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| catalog-motion | pass | 18.2 |  |
| catalog-ability | pass | 17.3 |  |
| world-presentation | pass | 20.8 |  |
| home-lead | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| red-pc-items | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| field-encounters | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| reward-fault-guards | pass | 17.9 |  |
| weather-reward-witness | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| whirlwind | timeout | 103.4 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| move-failure | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| source-maps | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| source-events | pass | 105.6 |  |
| source-text | timeout | 103.5 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| scripted-npc | pass | 18.9 |  |
| generic-actors | pass | 21.5 |  |
| source-map-activation | pass | 20.4 |  |
| cerulean-content | timeout | 145.8 | command timed out after initialize.ready; the suite was still running when the deadline fired |
| cerulean-story | timeout | 103.4 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| cerulean-scenes | pass | 22.5 |  |
| cerulean-routes | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| tutorial-escort | pass | 22.6 |  |
| kanto-scenes | pass | 19.2 |  |
| kanto-services | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| common-abilities | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| cerulean-ambient-dialogue | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| entry-abilities | pass | 18.7 |  |
| contact-abilities | timeout | 103.4 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| field-moves | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| field-world | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| vermilion-gifts | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| vermilion-story | pass | 36.2 |  |
| daycare | pass | 37.0 |  |
| vermilion-preparation | pass | 19.1 |  |
| vermilion-ship | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| field-acquisition | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| vermilion-abilities | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| vermilion-catalog | fail | 41.5 | runtime error: dev/harness.lua:559: runtime contracts failed: vermilion-catalog: Package-derived inventory preserves earlier paths and gives every actor one owner => dev/contracts.lua:476: not enough memory / vermilion-catalog: Native isolated map cells, phase and collision: VermilionGym => dev/cont |
| cave-encounters | timeout | 103.3 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| pickup | pass | 18.4 |  |
| grass-cut | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| vermilion-ambient | timeout | 103.1 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| battle-presentation | fail | 26.9 | runtime error: dev/harness.lua:559: runtime contracts failed: battle-presentation: Learning replaces the battlefield behind every learning phase => dev/contracts.lua:476: dev/battlePresentationContracts.lua:6: 0 ~= 1 / battle-presentation: Move select keeps the back sprite and one shared box border  |
| approved-qol | pass | 18.1 |  |
| npc-trades | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| saffron-guards | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| field-travel | pass | 25.0 |  |
| source-encounters | pass | 19.5 |  |
| field-gear | pass | 17.8 |  |
| celadon-services | timeout | 103.2 | ready-handshake timeout after dev/catalog.lua:177: not enough memory; boot had entered state.title |
| postgame-statics | pass | 17.6 |  |

A ready-handshake timeout whose boot trace says `dev/catalog.lua:177: not enough memory` is the catalog path-table failure.
The game had entered `state.title`, then `catalog.lua` ran out of memory, and the harness never received ready.
Integration `f5ce3dfd` buckets those path checks. This baseline does not.

## Host failures by reason

- 42 fail: AssertionError
- 20 error: missing file ps_data_abilities.ts
- 15 error: missing file pins.json
- 13 error: AssertionError
- 12 error: ValueError
- 9 error: ModuleNotFoundError
- 9 error: missing file manifest.json
- 8 error: tools.verify_moves.fetch_pokeapi.SourceError
- 6 error: missing file lua
- 5 skip: Linux resident guard requires a real /proc pid
- 2 error: missing file text_2.asm
- 1 skip: Darwin kernel ownership proof
- 1 skip: macOS libproc proc_pid_rusage footprint
- 1 error: missing file text_7.asm
- 1 error: missing file text_3.asm
- 1 error: missing file font.png
- 1 error: missing file venusaur.png
- 1 error: missing file hall_of_fame.asm
- 1 error: missing file learn_move.asm
- 1 error: missing file text.asm
- 1 error: IndexError
- 1 error: missing file PewterGym.asm
- 1 error: missing file HallOfFame.asm
- 1 error: EEE..FF...
- 1 error: missing file npc-trades
- 1 error: SystemExit
- 1 error: .E...FFEE
- 1 fail: ValueError

Skips are the Darwin footprint checks and the Linux `/proc` resident guard in the restart tests.
`ModuleNotFoundError` is the missing `gap_move_cases` module.
The sdk-compile errors are the same `world/sourceMaps.lua` provenance pin as `make compile`.

