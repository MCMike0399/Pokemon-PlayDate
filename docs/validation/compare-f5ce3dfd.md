# Comparison against f5ce3dfd

The baseline is untouched `b456876f`. This run is `f5ce3dfd966b0d9c1ce86453ea66cbd5c5e1494c`, which is `integration/finish-game` after W0-4a.
Pure-host and sdk-compile ran every test in those classes. Contract suites re-ran only where the baseline was not a pass. `make compile` and harness-smoke ran once.

## Counts on f5ce3dfd

| Class | Pass | Fail | Error | Skip | Timeout |
|---|---:|---:|---:|---:|---:|
| pure-host | 1527 | 14 | 74 | 8 | 0 |
| sdk-compile | 13 | 0 | 0 | 0 | 0 |
| simulator | 1 | 0 | 0 | 0 | 0 |
| device | 53 | 12 | 0 | 0 | 2 |

The device row is those 67 contract suites, not all 130. sdk-compile is the 12 classified tests plus `command:make-compile`. The simulator row is `command:harness-smoke` only.
gate_compare found 131 differences against the matching baseline identities.
The comparison includes only identities this run executed, so suites and simulator journeys that were not re-run are not missing tests.

## Suites that are still not a pass

| Suite | Baseline | f5ce3dfd | Reason |
|---|---|---|---|
| healing-composition | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: healing-composition: Healing layout uses pinned OAM offsets/flips and unchanged source masks => dev/contracts.lua:476: not enough memory / healing-composition: Native1/2/6-party compositions match source OAM over actual map and translated |
| brock-field-items | fail | fail | runtime error: dev/harness.lua:559: runtime contracts failed: brock-field-items: actual post-build failure restores source position/actors, retained bag and sprite membership without charge => dev/contracts.lua:476: dev/fieldItemContracts.lua:118: assertion failed! |
| cerulean-catalog | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: cerulean-catalog: Exact immutable additions leave all 2494 protected names and metadata intact => dev/contracts.lua:476: not enough memory; supported live state restored / cerulean-catalog: Private unvisited map terrain and collision: Bru |
| comprehensive-catalog | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: comprehensive-catalog: Full inventory declares original1635 and859 additions with all8 unvisited maps => dev/contracts.lua:476: not enough memory / comprehensive-catalog: Named exporter protocol rejects invalid sparse unsafe and duplicate |
| field-encounters | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: field-encounters: actual pinned BlueForest byte rate and both Electric source rows match independent literal vectors => dev/contracts.lua:476: not enough memory |
| source-maps | timeout | timeout | command timed out |
| cerulean-content | timeout | timeout | command timed out |
| cerulean-ambient-dialogue | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: cerulean-ambient-dialogue: actual ambient interaction 7 byte boundary 0 => dev/contracts.lua:476: dev/ceruleanAmbientDialogueContracts.lua:32: attempt to index a nil value (global 'CeruleanSceneContracts') / cerulean-ambient-dialogue: act |
| field-world | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: field-world: field-world: Save Continue resets Cut under tree with old position and unrelated delta => dev/contracts.lua:476: dev/fieldWorldContracts.lua:274: world/sourceMaps.lua:428: unknown canonical source tile: base:2 |
| vermilion-gifts | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: vermilion-gifts: pokered:POKEMON_FAN_CLUB:objects:5 replaced session rejects pre-choice dialog callback => dev/contracts.lua:476: dev/kantoServicesContracts.lua:121: not enough memory / vermilion-gifts: pokered:POKEMON_FAN_CLUB:objects:5  |
| vermilion-catalog | fail | fail | runtime error: dev/harness.lua:559: runtime contracts failed: vermilion-catalog: Package-derived inventory preserves earlier paths and gives every actor one owner => dev/contracts.lua:476: not enough memory / vermilion-catalog: Native isolated map cells, phase and collision: VermilionGym => dev/cont |
| grass-cut | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: grass-cut: grass-cut: reset preserves unrelated deltas and rejects a partial changed source block => dev/contracts.lua:476: dev/grassCutContracts.lua:560: world/sourceMaps.lua:428: unknown canonical source tile: base:2 |
| battle-presentation | fail | fail | runtime error: dev/harness.lua:559: runtime contracts failed: battle-presentation: Learning replaces the battlefield behind every learning phase => dev/contracts.lua:476: dev/battlePresentationContracts.lua:6: 0 ~= 1 / battle-presentation: Move select keeps the back sprite and one shared box border  |
| npc-trades | timeout | fail | runtime error: dev/harness.lua:559: runtime contracts failed: npc-trades: Route2TradeHouse actual picker cancellation, stale reentry, species/item guards and successful trade => dev/contracts.lua:476: not enough memory / npc-trades: UndergroundPathRoute5 actual picker cancellation, stale reentry, sp |

The pass-to-fail result is `tools.tests.test_coverage_matrix.CurrentMatrixTests.test_complete_source_indices_without_completion_promotion`.

The pure-host count is every classified method in that class.
A separate `unittest` load of `tools/tests` on this commit imports 1642 tests: 1651 classified methods, with 9 modules left unloaded because `gap_move_cases` is missing.
Of those 1651, 1623 are pure-host, 12 are sdk-compile, and 16 are simulator.
The 1593 ran / 18 fail / 28 error / 12 skip figure is a different host collection. It is not this runner's count, and this report does not rewrite the per-test results to match it.

- 66 outcome
- 61 timeout
- 3 unexpected
- 1 skip

## Differences

| Identity | Kind | Baseline | f5ce3dfd |
|---|---|---|---|
| command:harness-smoke | timeout | timeout | pass |
| command:make-compile | outcome | fail | pass |
| contracts:ability-compatibility | timeout | timeout | pass |
| contracts:battle-items | timeout | timeout | pass |
| contracts:battle-rewards-v1 | timeout | timeout | pass |
| contracts:bide-teaching | timeout | timeout | pass |
| contracts:brock-integration | timeout | timeout | pass |
| contracts:brock-mechanics | timeout | timeout | pass |
| contracts:capture-animation | timeout | timeout | pass |
| contracts:cave-encounters | timeout | timeout | pass |
| contracts:celadon-services | timeout | timeout | pass |
| contracts:cerulean-ambient-dialogue | timeout | timeout | fail |
| contracts:cerulean-catalog | timeout | timeout | fail |
| contracts:cerulean-routes | timeout | timeout | pass |
| contracts:cerulean-story | timeout | timeout | pass |
| contracts:charge-lock | timeout | timeout | pass |
| contracts:charge-own-tempo | timeout | timeout | pass |
| contracts:combat | timeout | timeout | pass |
| contracts:common-abilities | timeout | timeout | pass |
| contracts:comprehensive-catalog | timeout | timeout | fail |
| contracts:contact-abilities | timeout | timeout | pass |
| contracts:early-abilities | timeout | timeout | pass |
| contracts:earned-b-moves | timeout | timeout | pass |
| contracts:event-catalog | timeout | timeout | pass |
| contracts:field-acquisition | timeout | timeout | pass |
| contracts:field-encounters | timeout | timeout | fail |
| contracts:field-moves | timeout | timeout | pass |
| contracts:field-world | timeout | timeout | fail |
| contracts:grass-cut | timeout | timeout | fail |
| contracts:growth | timeout | timeout | pass |
| contracts:healing-composition | timeout | timeout | fail |
| contracts:held-items | timeout | timeout | pass |
| contracts:home-lead | timeout | timeout | pass |
| contracts:kanto-services | timeout | timeout | pass |
| contracts:learning | timeout | timeout | pass |
| contracts:move-failure | timeout | timeout | pass |
| contracts:npc-trades | timeout | timeout | fail |
| contracts:npcMotionContracts | timeout | timeout | pass |
| contracts:npcMotionLegacyContracts | outcome | fail | pass |
| contracts:pewterInstallContracts | timeout | timeout | pass |
| contracts:pewterProviderContracts | timeout | timeout | pass |
| contracts:poison-fang | timeout | timeout | pass |
| contracts:protect | timeout | timeout | pass |
| contracts:red-pc-items | timeout | timeout | pass |
| contracts:roost-predicates | timeout | timeout | pass |
| contracts:saffron-guards | timeout | timeout | pass |
| contracts:secondaries | timeout | timeout | pass |
| contracts:session | timeout | timeout | pass |
| contracts:session-bridge | timeout | timeout | pass |
| contracts:source-text | timeout | timeout | pass |
| contracts:specimen-ownership | timeout | timeout | pass |
| contracts:stage-reset | timeout | timeout | pass |
| contracts:strength-boulder | outcome | fail | pass |
| contracts:substitute | timeout | timeout | pass |
| contracts:substitute-seams | timeout | timeout | pass |
| contracts:teaching | timeout | timeout | pass |
| contracts:title-recovery-probe | timeout | timeout | pass |
| contracts:vermilion-abilities | timeout | timeout | pass |
| contracts:vermilion-ambient | timeout | timeout | pass |
| contracts:vermilion-gifts | timeout | timeout | fail |
| contracts:vermilion-ship | timeout | timeout | pass |
| contracts:weather-reward-witness | timeout | timeout | pass |
| contracts:whirlwind | timeout | timeout | pass |
| contracts:worldViewRollbackContracts | timeout | timeout | pass |
| tools.tests.test_audio_events.AudioBootTests.test_scores_load_on_first_play | outcome | fail | pass |
| tools.tests.test_bide_move_generation.BideProducerTests.test_original424_row_inverse_hash_unchanged_with_exact_added_bide | outcome | fail | pass |
| tools.tests.test_captivate_move_generation.CaptivateProducerTests.test_source_epoch_preservation_rejects_current_missing_rule | outcome | fail | pass |
| tools.tests.test_cerulean_journey.SourceContractTests.test_real_unified_cache_and_header_geometry_load_without_lua_or_sdk | outcome | error | pass |
| tools.tests.test_charge_move_generation.ChargeProducerTests.test_complete_source_epoch_requires_all_three_rules_and_preserves_original_hashes | outcome | fail | pass |
| tools.tests.test_coverage_matrix.CurrentMatrixTests.test_complete_source_indices_without_completion_promotion | outcome | pass | fail |
| tools.tests.test_coverage_release.ReleaseCoverageTests.test_release_fails_on_injected_reachable_unimplemented_move | unexpected | None | pass |
| tools.tests.test_early_combat_generator.EarlyCombatGeneratorTests.test_generated_projection_preserves_every_existing_scalar_and_unowned_effect | outcome | error | pass |
| tools.tests.test_earned_b_move_generation.EarnedBProducerTests.test_current_inverse_and_genuine_epoch16_export_preserve_all_original424_hashes | outcome | fail | pass |
| tools.tests.test_endgame_story.EndgameStoryTests.test_decisions_follow_the_story | outcome | fail | pass |
| tools.tests.test_entry_ability_witness_math.EntryAbilityWitnessMath.test_primary_critical_guard_and_gen5_formula | skip | error | skip |
| tools.tests.test_journey_parcel_fainted_lead.FaintedLeadParcelTests.test_fainted_lead_presses_the_party_slot_before_run | unexpected | None | pass |
| tools.tests.test_lane_d_endgame.LaneDEndgameTests.test_oak_can_cross_the_champion_warps | outcome | fail | pass |
| tools.tests.test_lane_d_endgame.LaneDEndgameTests.test_scripts_follow_pokered | outcome | fail | pass |
| tools.tests.test_lane_e_battle_item_use_text.BattleItemUseTextTests.test_note_cites_the_pokered_follow_ups_and_does_not_touch_the_pool | outcome | error | pass |
| tools.tests.test_lane_e_battle_item_use_text.BattleItemUseTextTests.test_potion_is_player_used_item_with_no_on_mon_row | outcome | error | pass |
| tools.tests.test_lane_e_battle_item_use_text.BattleItemUseTextTests.test_x_item_follow_up_is_the_rose_text_and_medicine_adds_no_invented_row | outcome | error | pass |
| tools.tests.test_lane_e_continue_e_acute.ContinueAcuteTests.test_continue_e_matches_pokered_tile_on_the_native_grid_after_the_note | outcome | error | pass |
| tools.tests.test_lane_e_credits_fidelity.CreditsFidelityTests.test_scroll_moves_whole_glyphs_and_the_first_card_stays_on_the_grid | outcome | fail | pass |
| tools.tests.test_lane_e_hall_of_fame_draw.HallOfFameDrawTests.test_player_name_is_on_the_hall_card | outcome | fail | pass |
| tools.tests.test_lane_e_hall_of_fame_fidelity.HallOfFameFidelityTests.test_card_cells_match_the_asm_and_do_not_share_ink | outcome | fail | pass |
| tools.tests.test_lane_e_hall_of_fame_fidelity.HallOfFameFidelityTests.test_every_info_and_red_row_keeps_its_own_cell | outcome | fail | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_accent_is_the_generator_lowercase_cell | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_accent_shares_the_lowercase_e_baseline_and_height | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_credits_bands_are_black_and_the_text_is_black | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_credits_mon_is_a_silhouette_and_the_window_hides_the_text | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_credits_scroll_moves_the_middle_band_and_masks_the_wrap | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_glyph_advances_match_the_font_and_the_colon_renders | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_player_name_box_matches_hof_display_player_stats | outcome | error | pass |
| tools.tests.test_lane_e_hof_credits_fidelity.HallOfFameCreditsFidelityTests.test_text_after_the_accent_still_draws | outcome | error | pass |
| tools.tests.test_lane_e_learn_forget_boxes.LearnForgetBoxTests.test_pokered_box_yes_no_list_and_saved_screen | outcome | error | pass |
| tools.tests.test_lane_e_learn_forget_sequence.LearnForgetSequenceTests.test_pokered_pauses_then_plays_swap_before_poof | outcome | error | pass |
| tools.tests.test_lane_e_move_sfx_crash.MoveSfxCrashTests.test_unknown_move_cue_does_not_assert | outcome | error | pass |
| tools.tests.test_lane_e_pewter_gym_guide.PewterGymGuideTest.test_guide_art_and_tile_match_pokered | outcome | error | pass |
| tools.tests.test_lane_e_postgame_continue.PostgameContinueTests.test_each_starter_reaches_pallet_from_a_hall_save | outcome | fail | pass |
| tools.tests.test_lane_e_the_end_hold.TheEndHoldTests.test_the_end_stays_up_for_the_pokered_hold_before_the_title | outcome | error | pass |
| tools.tests.test_lane_e_trainer_defeated_text.TrainerDefeatedTextTests.test_rival_and_ordinary_trainer_put_the_name_on_row_16 | outcome | error | pass |
| tools.tests.test_lane_e_yen_glyph.YenGlyphTests.test_money_figures_draw_with_the_gb_font | outcome | fail | pass |
| tools.tests.test_lane_e_yes_no_box.YesNoBoxTests.test_live_yes_no_uses_the_tile_box_and_the_cursor_column | outcome | fail | pass |
| tools.tests.test_lane_g_front_end.LaneGFrontEndTests.test_title_mons_do_not_cover_the_copyright | outcome | fail | pass |
| tools.tests.test_lane_h_cerulean_cave.CeruleanCaveSourceTests.test_runtime_hides_mewtwo_clears_the_champion_and_continues_in_pallet | outcome | fail | pass |
| tools.tests.test_move_failure_phazing.MoveFailurePhazingTests.test_generated_inventory_is_complete_and_pins_the_default_gen5_oracle | outcome | fail | pass |
| tools.tests.test_move_failure_phazing.MoveFailurePhazingTests.test_missing_new_move_and_invalid_support_decisions_are_rejected | outcome | fail | pass |
| tools.tests.test_move_producer_contract.ProducerPreservationTests.test_original_early_combat_hashes_are_not_updated | outcome | fail | pass |
| tools.tests.test_name_rater_bounds.NameRaterBoundsTests.test_off_map_event_is_skipped_and_in_map_event_is_dispatched | unexpected | None | pass |
| tools.tests.test_poison_fang_generation.PoisonFangProducerTests.test_original424_inverse_oracle_unchanged_and_current_effect_rollback_rejects | outcome | fail | pass |
| tools.tests.test_prebrock_move_generation.PreBrockProducerTests.test_legacy_inverse_keeps_original_scalar_effect_oracles | outcome | fail | pass |
| tools.tests.test_production_build.ProductionBuildTests.test_harness_compiled_inventory_keeps_every_original_dev_import | outcome | error | pass |
| tools.tests.test_production_build.ProductionBuildTests.test_overlay_rejects_missing_or_duplicate_slots | outcome | error | pass |
| tools.tests.test_production_build.ProductionBuildTests.test_production_compiled_inventory_excludes_all_dev_modules | outcome | error | pass |
| tools.tests.test_production_build.ProductionBuildTests.test_retained_bundle_can_be_the_published_output | outcome | error | pass |
| tools.tests.test_production_build.ProductionBuildTests.test_staging_preserves_every_non_entry_source_asset | outcome | error | pass |
| tools.tests.test_production_build.ProductionBuildTests.test_startup_baseline_retains_dev_and_identifies_the_original_source | outcome | error | pass |
| tools.tests.test_protection_move_generation.ProtectionProducerTests.test_current_exact_inverse_keeps_original424_oracle_and_validates_bide_flags_first | outcome | fail | pass |
| tools.tests.test_rain_move_generation.RainProducerTests.test_original424_hash_and_current_exact_metadata_and_payload_inverse | outcome | fail | pass |
| tools.tests.test_region_registrations.RegionRegistrationTests.test_generation_is_deterministic_and_all_new_chunks_are_content_addressed | outcome | error | pass |
| tools.tests.test_region_registrations.RegionRegistrationTests.test_staged_owner_and_import_drift_are_rejected_with_unchanged_checkout | outcome | fail | pass |
| tools.tests.test_region_registrations.RegionRegistrationTests.test_staging_race_rejects_copied_owner_and_import_drift | outcome | error | pass |
| tools.tests.test_region_registrations.RegionRegistrationTests.test_transformed_records_and_rosters_equal_actual_sdk_export | outcome | error | pass |
| tools.tests.test_region_registrations.RegionRegistrationTests.test_unqualified_copied_kanto_declaration_cannot_survive_staging | outcome | error | pass |
| tools.tests.test_roost_move_generation.RoostProducerTests.test_exact_current_inverse_retains_original424_hash_and_rejects_unowned_effects | outcome | fail | pass |
| tools.tests.test_self_ko_move_generation.SelfKOProducerTests.test_current_inverse_and_missing_current_flags_fail_closed | outcome | fail | pass |
| tools.tests.test_side_move_generation.SideProducerTests.test_explicit_current_epoch_keeps_original424_inverse_hash | outcome | fail | pass |
| tools.tests.test_source_warp_eligibility.SourceWarpEligibility.test_region_qualification_binds_fresh_export_to_copied_input_bytes | outcome | error | pass |
| tools.tests.test_timer_runtime.TimerRuntimeTests.test_production_pdz_imports_application_overrides | outcome | error | pass |
| tools.tests.test_vermilion_acquisition.PlanningBoundaryTests.test_real_prepared_geometry_has_common_grass_lanes_and_honest_cave_gap | outcome | error | pass |
| tools.tests.test_worry_seed_generation.WorrySeedProducerTests.test_current_epoch_exact_inverse_preserves_all_original_oracles | outcome | fail | pass |

