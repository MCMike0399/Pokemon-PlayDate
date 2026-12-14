# Host test triage

This file classifies every host-suite red recorded on `integration/finish-game` at `b456876f`. The packet lists 43 failures and 87 errors. Lane W0-4b fixes host stubs and obsolete behavior checks. It does not refresh frozen proof hashes and it does not edit hardcoded paths.

## Command

Both counts use this command from the repository root. `PLAYDATE_SDK_PATH` is unset. `/tmp/lua-5.4.7` and `/tmp/pokered` are not linked.

```bash
POKERED_REFERENCE_DIR=/home/ubuntu/pokered KANTO_REFERENCE=/home/ubuntu/pokered python3 -m unittest discover -s tools/tests
```

`/home/ubuntu/pokered` is detached at `af519899719f0754965776faac0e836a3b906e6d`. Lua is `/usr/bin/lua5.4` (5.4.6). Pillow is 12.1.0. The Playdate SDK is not installed, and the B2W2 move cache is absent. `docs/validation/host-tests.md` asks for the SDK and that cache. This command is the unrestricted discover used when the SDK is absent. It is the command behind the before count.

A pass is a test that finishes without failure, error, or skip.

## Before

Ran 1596 tests in 166.240s.

| Result | Count |
| --- | ---: |
| Failures | 43 |
| Errors | 86 |
| Skipped | 11 |
| Passes | 1456 |

1456 = 1596 - 43 - 86 - 11.

The packet has 87 errors. The extra error is `test_individual_data.IndividualDataTests.test_unchanged_primary_c_stats_against_ten_literal_vectors`. That test compiles `poke_tool.c`. This machine has gcc 13.3, so the test passes. The packet row remains in the table as env/SDK, owner W0-0.

Log: the before run was captured before these commits. The after run uses the same command and the same machine, without the temporary Lua and pokered links used only to confirm the import stub.

## After

Ran 1596 tests in 167.219s.

| Result | Count |
| --- | ---: |
| Failures | 32 |
| Errors | 85 |
| Skipped | 11 |
| Passes | 1468 |

1468 = 1596 - 32 - 85 - 11.

The same 1596 tests ran. Failures fell by 11 (43 to 32). Errors fell by 1 (86 to 85). Passes rose by 12 (1456 to 1468). Skips stayed at 11. No new failure or error appeared. The 12 cleared tests are the behavior checks in `6743142a` and `f8956f09`.

## Module list

W0-4b writes only these files:

- `tools/tests/playdate_import_stub.lua`
- `tools/tests/test_audio_events.py`
- `tools/tests/test_endgame_story.py`
- `tools/tests/test_lane_d_endgame.py`
- `tools/tests/test_lane_e_credits_fidelity.py`
- `tools/tests/test_lane_e_hall_of_fame_draw.py`
- `tools/tests/test_lane_e_hall_of_fame_fidelity.py`
- `tools/tests/test_lane_e_hof_credits_fidelity.py`
- `tools/tests/test_lane_e_move_sfx_crash.py`
- `tools/tests/test_lane_e_postgame_continue.py`
- `tools/tests/test_lane_e_yen_glyph.py`
- `tools/tests/test_lane_e_yes_no_box.py`
- `tools/tests/test_lane_h_cerulean_cave.py`
- `docs/validation/host-tests-triage.md`

`tools/tests/_env.py` and `tools/tests/test_production_door_budget.py` are untouched. Nothing under `Source/` changed.

## Class counts

The table has one row for each of the 130 packet reds.

| Class | Reds |
| --- | ---: |
| env/SDK | 70 |
| stale pin | 33 |
| obsolete | 16 |
| real defect | 11 |

Twelve obsolete rows are behavior checks in `6743142a` and `f8956f09`. Four obsolete rows still fail. They apply a parked patch and do not observe a result. Their owners are M1-BATUI (battle slide, wants-to-fight) and M1-FRONT (screen font grid).

## Fixes

| Commit | What it checks |
| --- | --- |
| `6743142a` | Host `import` loads `Source/<name>.lua`. `drawYesNo` uses the box at column 14, row 7, and draws NO on row 10. |
| `f8956f09` | First `scoreTicks` loads `audio/score/<name>` once. `formatMoney(1234)` is `  ¥1234`. `KantoSynth.sfx` of an unknown name returns false. The Cerulean continue probe supplies `questFlag`. |

The eight Hall of Fame and credits errors in `test_lane_e_hof_credits_fidelity` still fail this command because `/tmp/lua-5.4.7/src/lua` and `/tmp/pokered` are absent. With those paths present, the same eight tests failed on `import` and then passed after the stub. They are env/SDK, owner W0-4a. The stub is already in their snippets.

## Left for other lanes

| Owner | Reds | Work |
| --- | ---: | --- |
| W0-4a | 43 | Hardcoded `~/Developer`, `/tmp/pokered`, `/tmp/lua-5.4.7`, and reference paths. Includes the eight Hall of Fame path errors. |
| W0-4c | 43 | Frozen inverse digest `ad40fd9b` (live `0e662bef`), journey projections, art freezes, Pallet/lab startup body, and the real defects below. Do not refresh a hash to clear a row. |
| W0-0 | 26 | Playdate SDK, Simulator.ini, the B2W2 cache, and a C compiler for the recorded individual-data error. |
| M1-BATUI | 2 | Parked battle patches. |
| M1-FRONT | 2 | Parked screen-font patch. |
| W0-1 | 1 | `test_production_door_budget` errors on a missing Simulator.ini. The file stays with W0-1. |
| M1-ITEM | 1 | Evolution tag pin `6fdbaca8` versus live `8d72e54b`. |

Real defects, all owner W0-4c:

- Six rows (`test_region_registrations`, `test_source_warp_eligibility`) fail because `world/sourceMaps.lua` no longer matches the frozen Kanto export. That is defect `kanto-provenance` in `docs/validation/defect-register.md` on PR #14 (`cursor/w0-2-harvest`).
- Five `test_move_failure_phazing` rows fail because the move-support inventory does not cover the registry, including CUT. That defect is not in the W0-2 register.

## Rows

| Test id | Class | Cause | Owner lane | Fix or register |
| --- | --- | --- | --- | --- |
| `test_audio_sdk_probe.ProbeTests.test_output_must_be_durable_environment_evidence` | env/SDK | Hardcoded PlaydateSDK/VERSION.txt path is absent. | W0-4a | none |
| `test_brock_preparation.CaptureAndRecoveryTests.test_identified_source_training_lanes_are_real_blue_grass_not_door_shortcuts` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_brock_warp_reentry.WarpReentryTests.test_actual_recovery_arrival_requires_a_real_step_before_return` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_brock_warp_reentry.WarpReentryTests.test_current_bottom_edge_mat_keeps_outward_input_without_detour` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_brock_warp_reentry.WarpReentryTests.test_nonreversible_off_step_is_rejected_before_input` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_brock_warp_reentry.WarpReentryTests.test_occupied_adjacent_warp_uses_real_off_and_back_and_exact_other_arrival` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_brock_warp_reentry.WarpReentryTests.test_occupied_only_exit_cannot_be_mistaken_for_a_successful_warp` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_brock_warp_reentry.WarpReentryTests.test_single_step_warp_is_left_and_reentered_through_reversible_source_cells` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_cerulean_journey.SourceContractTests.test_real_unified_cache_and_header_geometry_load_without_lua_or_sdk` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_contact_ability_sources.ContactAbilitySourceTests` | env/SDK | Hardcoded abilities oracle path is absent. | W0-4a | none |
| `test_device_cycle.DeviceMetricsCompileTests.test_device_metrics_compile_with_simulator_only_mailbox` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_device_cycle.SmokeCycleTests.test_bounded_cycle_archives_uncertain_attempt_without_relaunch` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_device_cycle.SmokeCycleTests.test_failed_gate_precedes_locks_and_device_access` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_device_simulator_smoke.SmokeBuildTests` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_early_combat_generator.EarlyCombatGeneratorTests.test_generated_projection_preserves_every_existing_scalar_and_unowned_effect` | stale pin | Early-combat generator rejects an unowned effect change against its frozen contract. | W0-4c | none |
| `test_endgame_story.EndgameStoryTests` | env/SDK | setUpClass runs git in ~/Developer/Pokemon-PlayDate-env/pokered, which is absent. | W0-4a | none. Stub 6743142a is in the probe |
| `test_entry_ability_witness_math.EntryAbilityWitnessMath.test_primary_critical_guard_and_gen5_formula` | env/SDK | Hardcoded abilities oracle path is absent. | W0-4a | none |
| `test_field_move_data.FieldMoveDataTests` | env/SDK | Hardcoded field-move pin path is absent. | W0-4a | none |
| `test_field_world_data.FieldWorldDataTests.test_consumed_primary_sources_remain_pinned` | env/SDK | Hardcoded field-move pin path is absent. | W0-4a | none |
| `test_grass_cut_data.GrassCutDataTests` | env/SDK | Hardcoded field-move pin path is absent. | W0-4a | none |
| `test_hidden_items.HiddenItemTests.test_celadon_already_owns_the_twelve_coin_rows` | env/SDK | Hardcoded pokered checkout under Developer is absent. | W0-4a | none |
| `test_hidden_items.HiddenItemTests.test_generated_table_matches_the_pinned_sources` | env/SDK | Hardcoded pokered checkout under Developer is absent. | W0-4a | none |
| `test_individual_data.IndividualDataTests.test_unchanged_primary_c_stats_against_ten_literal_vectors` | env/SDK | Recorded error needs cc to compile poke_tool.c. This host has gcc 13.3 and the test passes. | W0-0 | none |
| `test_lane_a_boulder_push_grid.BoulderPushGridTest.test_sequence_65_boulder_moves_one_tile` | env/SDK | Hardcoded pokered checkout under Developer is absent. | W0-4a | none |
| `test_lane_e_battle_intro_slide.BattleIntroSlideTests.test_mid_slide_frames_have_no_hud_and_no_starter` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_battle_item_use_text.BattleItemUseTextTests.test_note_cites_the_pokered_follow_ups_and_does_not_touch_the_pool` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_battle_item_use_text.BattleItemUseTextTests.test_potion_is_player_used_item_with_no_on_mon_row` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_battle_item_use_text.BattleItemUseTextTests.test_x_item_follow_up_is_the_rose_text_and_medicine_adds_no_invented_row` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_battle_review.LaneEBattleReviewTest.test_steel_against_grass_poison_is_neutral` | env/SDK | Hardcoded pokered checkout under Developer is absent. | W0-4a | none |
| `test_lane_e_cave_encounter_memory.CaveEncounterMemoryTest.test_cave_encounters_fit` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_city_to_city_switch_memory.CityToCitySwitchMemoryTest.test_cerulean_cave_warp_stays_under_budget` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_city_to_city_switch_memory.CityToCitySwitchMemoryTest.test_live_viridian_switch_stays_under_budget` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_continue_e_acute.ContinueAcuteTests.test_continue_e_matches_pokered_tile_on_the_native_grid_after_the_note` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_departed_tile_heap.DepartedTileHeapTest.test_return_to_the_center_stays_within_96_kib` | env/SDK | Playdate Simulator.ini is missing. | W0-0 | none |
| `test_lane_e_fly_contract.FlyContractTest.test_fly_visited_cities_stays_under_the_pool` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_fly_memory.FlyMemoryTest.test_every_visited_city_can_fly` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_fly_memory.FlyMemoryTest.test_viridian_fly_to_fuchsia_stays_under_budget` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_harness_trace.HarnessTraceTest.test_cerulean_command_snapshots_return` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_harness_trace.HarnessTraceTest.test_nonfinal_command_snapshot_has_a_player` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_hof_continue_releases_hall.HallContinueReleaseTest.test_hall_continue_matches_pallet_and_walks_four` | env/SDK | Playdate Simulator.ini is missing. | W0-0 | none |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_accent_is_the_generator_lowercase_cell` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_accent_shares_the_lowercase_e_baseline_and_height` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_credits_bands_are_black_and_the_text_is_black` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_credits_mon_is_a_silhouette_and_the_window_hides_the_text` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_credits_scroll_moves_the_middle_band_and_masks_the_wrap` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_glyph_advances_match_the_font_and_the_colon_renders` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_player_name_box_matches_hof_display_player_stats` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_text_after_the_accent_still_draws` | env/SDK | Baseline dies on /tmp/lua-5.4.7 or /tmp/pokered. With those paths the failure was import nil, which stub 6743142a clears. | W0-4a | none. Stub 6743142a |
| `test_lane_e_learn_forget_boxes.LearnForgetBoxTests.test_pokered_box_yes_no_list_and_saved_screen` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_learn_forget_sequence.LearnForgetSequenceTests.test_pokered_pauses_then_plays_swap_before_poof` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_move_sfx_crash.MoveSfxCrashTests.test_unknown_move_cue_does_not_assert` | obsolete | Source split missed KantoSynth.sfx. An unknown cue returns false and does not throw. | W0-4b | f8956f09 |
| `test_lane_e_party_import.PartyImportTests.test_boot_opens_party_status_and_trainer_card` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_lane_e_pewter_gym_guide.PewterGymGuideTest.test_guide_art_and_tile_match_pokered` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_revisit_leak.RevisitLeakTest.test_thirty_pallet_center_trips_grow_under_eight_kib` | env/SDK | Playdate Simulator.ini is missing. | W0-0 | none |
| `test_lane_e_the_end_hold.TheEndHoldTests.test_the_end_stays_up_for_the_pokered_hold_before_the_title` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_trainer_defeated_text.TrainerDefeatedTextTests.test_rival_and_ordinary_trainer_put_the_name_on_row_16` | env/SDK | Hardcoded /tmp/pokered is absent. | W0-4a | none |
| `test_lane_e_viridian_sleepy_retrigger_heap.SleepyRetriggerHeapTest.test_retriggers_stay_near_the_first_heap` | env/SDK | Playdate Simulator.ini is missing. | W0-0 | none |
| `test_link_cable_celadon.CeladonLinkCableTests.test_walk_buy_and_evolve_kadabra_before_the_elite_four` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_move_failure_phazing.MoveFailurePhazingTests.test_damage_and_partial_status_special_cases_cannot_pass_as_plain_attacks (move='dreamEater')` | real defect | dreamEater: Move-support inventory does not cover the registry. CUT is owned in field data and absent from the 425-entry inventory. | W0-4c | none in the W0-2 register |
| `test_move_failure_phazing.MoveFailurePhazingTests.test_damage_and_partial_status_special_cases_cannot_pass_as_plain_attacks (move='metronome')` | real defect | metronome: Move-support inventory does not cover the registry. CUT is owned in field data and absent from the 425-entry inventory. | W0-4c | none in the W0-2 register |
| `test_move_failure_phazing.MoveFailurePhazingTests.test_damage_and_partial_status_special_cases_cannot_pass_as_plain_attacks (move='razorWind')` | real defect | razorWind: Move-support inventory does not cover the registry. CUT is owned in field data and absent from the 425-entry inventory. | W0-4c | none in the W0-2 register |
| `test_npc_trades.NPCTradeDataTests.test_all_source_dialogue_branches_and_literal_species` | env/SDK | Hardcoded npc-trades reference path is absent. | W0-4a | none |
| `test_npc_trades.NPCTradeDataTests.test_corrupt_source_rejected_before_generation` | env/SDK | Hardcoded npc-trades reference path is absent. | W0-4a | none |
| `test_npc_trades.NPCTradeDataTests.test_exact_nine_original_identities` | env/SDK | Hardcoded npc-trades reference path is absent. | W0-4a | none |
| `test_npc_trades.NPCTradeDataTests.test_generated_data_is_current` | env/SDK | Hardcoded npc-trades reference path is absent. | W0-4a | none |
| `test_production_build.ProductionBuildTests` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_production_door_budget.ProductionDoorBudgetTests.test_oak_grass_door_stays_under_the_guard` | env/SDK | Simulator.ini is missing, so the test errors before it can skip. | W0-1 | none |
| `test_refresh_move_proofs.RefreshMoveProofTests.test_verified_rows_take_current_hashes_and_gaps_stay` | stale pin | The coverage pin cites "Rattata level7 natural initializer". The live contract names that test at level 23. The pin stays. | W0-4c | none |
| `test_region_registrations.RegionRegistrationTests.test_generation_is_deterministic_and_all_new_chunks_are_content_addressed` | real defect | world/sourceMaps.lua provenance no longer matches the frozen Kanto export. | W0-4c | PR #14, defect kanto-provenance |
| `test_region_registrations.RegionRegistrationTests.test_transformed_records_and_rosters_equal_actual_sdk_export` | real defect | world/sourceMaps.lua provenance no longer matches the frozen Kanto export. | W0-4c | PR #14, defect kanto-provenance |
| `test_region_registrations.RegionRegistrationTests.test_unqualified_copied_kanto_declaration_cannot_survive_staging` | real defect | world/sourceMaps.lua provenance no longer matches the frozen Kanto export. | W0-4c | PR #14, defect kanto-provenance |
| `test_runtime_move_coverage.RuntimeCoverageTests` | env/SDK | Pinned B2W2 move_changelog.csv is absent. | W0-0 | none |
| `test_saffron_guards.SaffronGuardDataTests.test_flag_priority_and_full_text` | env/SDK | Hardcoded saffron-guards manifest path is absent. | W0-4a | none |
| `test_saffron_guards.SaffronGuardDataTests.test_generated_bytes` | env/SDK | Hardcoded saffron-guards manifest path is absent. | W0-4a | none |
| `test_saffron_guards.SaffronGuardDataTests.test_only_current_guards_active` | env/SDK | Hardcoded saffron-guards manifest path is absent. | W0-4a | none |
| `test_saffron_guards.SaffronGuardDataTests.test_pin_mutation_rejected` | env/SDK | Hardcoded saffron-guards manifest path is absent. | W0-4a | none |
| `test_saffron_guards.SaffronGuardDataTests.test_prepared_source_identities` | env/SDK | Hardcoded saffron-guards manifest path is absent. | W0-4a | none |
| `test_saffron_guards.SaffronGuardDataTests.test_source_positions_and_asymmetric_talk` | env/SDK | Hardcoded saffron-guards manifest path is absent. | W0-4a | none |
| `test_source_warp_eligibility.SourceWarpEligibility.test_region_qualification_binds_fresh_export_to_copied_input_bytes` | real defect | world/sourceMaps.lua provenance no longer matches the frozen Kanto export. | W0-4c | PR #14, defect kanto-provenance |
| `test_substitute_generation.SubstituteProducerTests` | env/SDK | Hardcoded abilities oracle path is absent. | W0-4a | none |
| `test_substitute_seams.SubstituteSeamTests` | env/SDK | Hardcoded abilities oracle path is absent. | W0-4a | none |
| `test_timer_runtime.TimerRuntimeTests.test_generation_is_reproducible_and_check_does_not_repair` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_timer_runtime.TimerRuntimeTests.test_installed_candidate_has_only_the_exact_queue_clear_change` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_timer_runtime.TimerRuntimeTests.test_production_pdz_imports_application_overrides` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_timer_runtime.TimerRuntimeTests.test_unpinned_sdk_fails_before_any_output_and_sdk_cannot_be_destination` | env/SDK | Harness cannot find a Playdate SDK. | W0-0 | none |
| `test_vermilion_ability_sources.VermilionAbilitySourceTests` | env/SDK | Hardcoded abilities oracle path is absent. | W0-4a | none |
| `test_vermilion_acquisition.PlanningBoundaryTests.test_real_prepared_geometry_has_common_grass_lanes_and_honest_cave_gap` | stale pin | canonical_startup_source rejected the Pallet/lab file. The parcel pin stays. | W0-4c | none |
| `test_audio_events.AudioBootTests.test_scores_load_on_first_play` | obsolete | Expected playdate.file.run(scorePath). First scoreTicks loads audio/score/<name> once. | W0-4b | f8956f09 |
| `test_bide_move_generation.BideProducerTests.test_original424_row_inverse_hash_unchanged_with_exact_added_bide` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_captivate_move_generation.CaptivateProducerTests.test_source_epoch_preservation_rejects_current_missing_rule` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_cerulean_observations.ProjectionTests.test_committed_owner_pin_is_not_stale` | stale pin | Generated journey projection does not match current source bytes. The JSON stays. | W0-4c | none |
| `test_cerulean_observations.ProjectionTests.test_deterministic_projection_matches_consumed_source_bytes` | stale pin | Generated journey projection does not match current source bytes. The JSON stays. | W0-4c | none |
| `test_charge_move_generation.ChargeProducerTests.test_complete_source_epoch_requires_all_three_rules_and_preserves_original_hashes` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_earned_b_move_generation.EarnedBProducerTests.test_current_inverse_and_genuine_epoch16_export_preserve_all_original424_hashes` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_evolution_generator.EvolutionGeneratorTests.test_only_five_stone_semantic_tags_change_preserving_ascii_names_prices_and_medicine` | stale pin | unchanged_sha256 6fdbaca8 differs from live 8d72e54b. The pin stays. | M1-ITEM | none |
| `test_lane_d_endgame.LaneDEndgameTests.test_oak_can_cross_the_champion_warps` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_d_endgame.LaneDEndgameTests.test_scripts_follow_pokered` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_e_audio_handoff.LaneEAudioHandoffTests.test_series_applies_to_main_compiles_and_passes_fidelity` | env/SDK | Hardcoded PlaydateSDK/bin/pdc path is absent. | W0-4a | none |
| `test_lane_e_battle_slide_in.BattleSlideInTests.test_patch_applies_and_allocates_nothing` | obsolete | The test applies a parked patch. The patch does not apply. It does not observe a drawn result. | M1-BATUI | none |
| `test_lane_e_credits_fidelity.CreditsFidelityTests.test_scroll_moves_whole_glyphs_and_the_first_card_stays_on_the_grid` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_e_hall_of_fame_draw.HallOfFameDrawTests.test_player_name_is_on_the_hall_card` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_e_hall_of_fame_fidelity.HallOfFameFidelityTests.test_card_cells_match_the_asm_and_do_not_share_ink` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_e_hall_of_fame_fidelity.HallOfFameFidelityTests.test_every_info_and_red_row_keeps_its_own_cell` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_e_postgame_continue.PostgameContinueTests.test_each_starter_reaches_pallet_from_a_hall_save` | obsolete | endgameStory.lua:3 calls Playdate import. The host stub loads the module. Not a draw failure. | W0-4b | 6743142a |
| `test_lane_e_screen_font_grid.LaneEScreenFontGridTests.test_applied_grid_uses_one_font_and_does_not_move_red` | obsolete | The test applies a parked patch. The patch does not apply. It does not observe a drawn result. | M1-FRONT | none |
| `test_lane_e_screen_font_grid.LaneEScreenFontGridTests.test_grid_patch_applies_and_keeps_the_title_layout` | obsolete | The test applies a parked patch. The patch does not apply. It does not observe a drawn result. | M1-FRONT | none |
| `test_lane_e_trainer_wants_to_fight.TrainerWantsToFightTests.test_patch_applies_and_cites_pokered` | obsolete | The test applies a parked patch. The patch does not apply. It does not observe a drawn result. | M1-BATUI | none |
| `test_lane_e_yen_glyph.YenGlyphTests.test_money_figures_draw_with_the_gb_font` | obsolete | Hall source no longer calls drawMoneyLine. formatMoney(1234) is '  ¥1234'. | W0-4b | f8956f09 |
| `test_lane_e_yes_no_box.YesNoBoxTests.test_live_yes_no_uses_the_tile_box_and_the_cursor_column` | obsolete | Source string expected NO on row 9. drawYesNo draws the box at 14,7 and NO at row 10. | W0-4b | 6743142a |
| `test_lane_g_front_end.LaneGFrontEndTests.test_title_mons_do_not_cover_the_copyright` | env/SDK | title.asm is read from POKERED or /tmp/pokered. Neither is set. | W0-4a | none |
| `test_lane_h_cerulean_cave.CeruleanCaveSourceTests.test_runtime_hides_mewtwo_clears_the_champion_and_continues_in_pallet` | obsolete | The explore double omitted questFlag. checkHall calls it. GameSession implements it. | W0-4b | f8956f09 |
| `test_move_failure_phazing.MoveFailurePhazingTests.test_generated_inventory_is_complete_and_pins_the_default_gen5_oracle` | real defect | Move-support inventory does not cover the registry. CUT is owned in field data and absent from the 425-entry inventory. | W0-4c | none in the W0-2 register |
| `test_move_failure_phazing.MoveFailurePhazingTests.test_missing_new_move_and_invalid_support_decisions_are_rejected` | real defect | Move-support inventory does not cover the registry. CUT is owned in field data and absent from the 425-entry inventory. | W0-4c | none in the W0-2 register |
| `test_move_producer_contract.ProducerPreservationTests.test_original_early_combat_hashes_are_not_updated` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_poison_fang_generation.PoisonFangProducerTests.test_original424_inverse_oracle_unchanged_and_current_effect_rollback_rejects` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_prebrock_move_generation.PreBrockProducerTests.test_legacy_inverse_keeps_original_scalar_effect_oracles` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_protection_move_generation.ProtectionProducerTests.test_current_exact_inverse_keeps_original424_oracle_and_validates_bide_flags_first` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_rain_move_generation.RainProducerTests.test_original424_hash_and_current_exact_metadata_and_payload_inverse` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_region_registrations.RegionRegistrationTests.test_staged_owner_and_import_drift_are_rejected_with_unchanged_checkout` | real defect | world/sourceMaps.lua provenance no longer matches the frozen Kanto export. | W0-4c | PR #14, defect kanto-provenance |
| `test_region_registrations.RegionRegistrationTests.test_staging_race_rejects_copied_owner_and_import_drift (relative='main.lua')` | real defect | world/sourceMaps.lua provenance no longer matches the frozen Kanto export. | W0-4c | PR #14, defect kanto-provenance |
| `test_roost_move_generation.RoostProducerTests.test_exact_current_inverse_retains_original424_hash_and_rejects_unowned_effects` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_runtime_sdk_evidence.RuntimeSDKEvidenceTests.test_current_projection_binds50_records` | stale pin | protect is stale because BattleConditions:endRound no longer matches the reviewed handler hash. The coverage pin stays. | W0-4c | none |
| `test_self_ko_move_generation.SelfKOProducerTests.test_current_inverse_and_missing_current_flags_fail_closed` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_side_move_generation.SideProducerTests.test_explicit_current_epoch_keeps_original424_inverse_hash` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
| `test_source_map_pipeline.SourceMapManifestTests.test_original_map_inputs_authored_pallet_and_renderers_are_unchanged` | stale pin | The startup wrapper of Source/data/maps.lua hashes to 9f413741, not the pinned 2d758127. The pin stays. | W0-4c | none |
| `test_substitute_art.SubstituteArtTests.test_every_existing_image_and_grid_matches_the_living_art_freeze` | stale pin | Frozen bytes of tilefactory.lua or dsl.lua differ from current source. The freeze stays. | W0-4c | none |
| `test_substitute_art.SubstituteArtTests.test_mechanics_producer_schema_rng_and_existing_case_names_are_unchanged` | stale pin | Frozen bytes of tilefactory.lua or dsl.lua differ from current source. The freeze stays. | W0-4c | none |
| `test_vermilion_acquisition.PlanningBoundaryTests.test_common_blue_tables_and_actual_machine_compatibility_are_projected` | stale pin | Generated journey projection does not match current source bytes. The JSON stays. | W0-4c | none |
| `test_vermilion_journey.ProjectionTests.test_generation_is_exact_and_pins_every_map_and_three_counter_teams` | stale pin | Generated journey projection does not match current source bytes. The JSON stays. | W0-4c | none |
| `test_worry_seed_generation.WorrySeedProducerTests.test_current_epoch_exact_inverse_preserves_all_original_oracles` | stale pin | Live inverse digest 0e662bef differs from frozen ad40fd9b. The pin stays. | W0-4c | none |
