# Lane E queue

Triage tree is `cursor/lane-k-qa` `22cb5974`, which merges `origin/main` `c98beb58b5d8da1bda6666d26cf8c01f10655864`. That main contains `3b22ef89` and `7644f3b2`. The notes other than Hall continue were checked on `9e60f48b` (`7644f3b2`); the only later main commit boots the Hall continue. Every `git apply --check` below is plain, with no `--3way`, on that tree. `MallocPoolSize` stayed `16645684`. No `Source/` edit is on this branch. PR #9 was not touched.

A Source patch stales `docs/validation/coverage-current.json`. Regenerate that snapshot when landing any note that edits `Source/`.

## Ranked

Finish-blockers first. The first row has no note that turns its test green.

1. **Open heap, do not land the current note.** `cursor/lane-h-postgame` `d7fedf599ceed34392acf8a0e8b203629cc50c11`. Note `tools/notes/lane-e-departed-tile-registry.patch`. Test `test_lane_e_departed_tile_registry`. **Obsolete as a fix.** `git apply --check` passes. Unpatched, the Viridian Center definition grows from 11162.9 KiB to 12088.3 KiB (925 KiB) after Mt. Moon, Route 4, and Cerulean. After the patch it still grows 12293.3 to 12752.4 (459 KiB). The bound is 96 KiB, so the test stays red. Cerulean City did inflate in that run.
2. **Still needed.** `cursor/lane-k-qa` `9e60f48b`. Note `tools/notes/lane-e-cut.patch`. Test `test_lane_e_cut.test_hm01_cut_is_a_normal_physical_move`. Red: `moveData has no cut row`. Green after `git apply`. pokered `moves.asm` is `CUT`, power 50, accuracy 95, PP 30. `hm01` teaches `"cut"`, and `LearningState` reads `moveData[move].name`, so teaching HM01 has no definition. Fly, Surf, Strength, and Flash are absent the same way; this note is only Cut.
3. **Still needed.** `cursor/lane-h-postgame` `d7fedf599ceed34392acf8a0e8b203629cc50c11`. Note `tools/notes/lane-e-postgame-scene-retry.patch`. Test `test_lane_e_postgame_scene_retry`. Red: `HideoutTowerController.advance` never calls `PostgameStory.ensureRuntime`. Green after apply. Without the retry, a boot that runs before the controller exists never wraps the Hall, Mew, or Mewtwo scene.
4. **Still needed.** `cursor/lane-k-qa` `9e60f48b`. Note `tools/notes/lane-e-yes-no-box.patch`. Test `test_lane_e_yes_no_box`. Red: `GbFont.drawYesNo is missing`. Green after apply. Learn, forget, and PC YES/NO still use the system-font menu.
5. **Still needed.** `cursor/lane-h-postgame` `d7fedf599ceed34392acf8a0e8b203629cc50c11`. Note `tools/notes/lane-e-type-display-names.patch`. Test `test_lane_e_type_display_names`. Red: the Hall card prints `PSYCHIC_TYPE` instead of `PSYCHIC`. Green after apply.
6. **Still needed.** `cursor/lane-i-device-perf` `d9d5432f6c43fe1672a8c909f6172670d7c85f04`. Note `tools/notes/lane-e-ability-message-order.patch`. Test `test_lane_e_ability_message_order`. Red: `It's super effective!` follows `ONIX held on with Sturdy!`. Green after apply.
7. **Still needed.** `cursor/lane-k-qa` `9e60f48b`. Note `tools/notes/lane-e-bag-yen.patch`. Test `test_lane_e_bag_yen`. Red: the bag still draws `"$"`. Green after apply.
8. **Still needed.** `cursor/lane-k-qa` `9e60f48b`. Note `tools/notes/lane-e-facility-spinner.patch`. Test `test_lane_e_spinner_sight`. Red: the Hideout spinner has no `remaining % 2 == 1` tile swap. Green after apply. Sight range already matches.

## Already landed

The paired test is green on this tree. `git apply --check` fails, or the note is not a patch.

| Note | Branch | SHA | Test | Reason |
| --- | --- | --- | --- | --- |
| `lane-e-hall-continue-boot.patch` | `cursor/lane-h-postgame` | `d7fedf59` | `test_lane_e_hall_continue_boot` | Landed in `6261d473` / `c98beb58`. The harness branch calls `PostgameStory.boot()`, and the landed test is green. The old diff does not apply. |
| `lane-e-cerulean-thief-trigger.patch` | `cursor/lane-k-qa` | `9e60f48b` | `test_lane_e_cerulean_thief_trigger` | Landed in `6966ba04`. Beaten or hidden tiles no longer dispatch the thief. |
| `lane-e-party-item-prompt.patch` | `cursor/lane-k-qa` | `9e60f48b` | `test_lane_e_party_item_prompt` | The two-line item prompt is already in the party push. |
| `lane-e-player-item-name.patch` | `cursor/lane-k-qa` | `9e60f48b` | `test_lane_e_player_item_name` | Item and prize lines already use the player name. |
| `lane-e-rival-defeat-name.patch` | `cursor/lane-k-qa` | `9e60f48b` | `test_lane_e_rival_defeat_name` | The Silph rival defeat already uses the rival name. |
| `lane-e-two-line-box.md` | `cursor/lane-k-qa` | `9e60f48b` | `test_lane_e_two_line_box` | No patch. The two-line page draws before the box advances. |
| `lane-e-trainer-pics.md` | `cursor/lane-k-qa` | `9e60f48b` | `test_lane_e_fidelity.LandedFidelityTests.test_elite_four_and_champion_pics` | No patch. Lorelei, Bruno, Agatha, Lance, and the champion pics match. |
| `lane-e-link-cable.patch` | `cursor/lane-h-postgame` | `d7fedf59` | `test_lane_e_link_cable_evolves` | Kadabra, Machoke, Graveler, and Haunter already evolve by `linkCable`. |
| `lane-e-the-end-hold.patch` | `cursor/lane-g-front-end` | `f36a1c19` | `test_lane_e_the_end_hold` | THE END already holds 300 ticks before the title. |
| `lane-e-battle-item-use-text.patch` | `cursor/lane-g-front-end` | `f36a1c19` | `test_lane_e_battle_item_use_text` | Potion and X-item lines already match the landed text. |
| `lane-e-trainer-defeated-text.patch` | `cursor/lane-g-front-end` | `f36a1c19` | `test_lane_e_trainer_defeated_text` | The name is already on the second row. |
| `lane-e-giovanni-bag-full.patch` | `cursor/lane-j-squirtle` | `6df84d43` | `test_lane_e_giovanni_bag_full` | A full bag already finishes on the gym no-room line. |
| `lane-e-party-list-import.patch` | `cursor/lane-i-device-perf` | `d9d5432f` | `test_lane_e_party_list_import` | `partyState.lua` already imports `game/gbFont` at load. |
| `lane-e-learn-name.patch` | `cursor/lane-i-device-perf` | `d9d5432f` | `test_lane_e_learn_name` | Ask pages already put the move name on the second line. The `visiblePrompt` hunk does not apply. |
| `lane-e-sendout-box.patch` | `cursor/lane-i-device-perf` | `d9d5432f` | `test_lane_e_sendout_box` | The settled page already uses `messageDialog:draw(true)`. The patch does not apply. |
| `lane-e-text-advance.patch` | `cursor/lane-i-device-perf` | `d9d5432f` | `test_lane_e_text_advance` | `textAdvance` already checks `type(dialog) == "table"` before `isActive`. |
| `lane-e-bicycle-road.patch` | `cursor/lane-i-device-perf` | `d9d5432f` | `test_lane_e_bicycle_road` | `DoorWarpSubstate:refuseBicycle` already returns before the fade and `switchZone`. The note still applies inside `load()` and would add a second check. Do not re-apply it. |

## Obsolete

| Note | Branch | SHA | Test | Reason |
| --- | --- | --- | --- | --- |
| `lane-e-departed-tile-registry.patch` | `cursor/lane-h-postgame` | `d7fedf59` | `test_lane_e_departed_tile_registry` | Applies, and the test stays red (459 KiB over a 96 KiB bound). |
| `lane-e-mew-gift-dispatch.patch` | `cursor/lane-h-postgame` | `d7fedf59` | `test_lane_e_mew_link_cable_gift` | Not a diff. The file says it is superseded, and the gift test is green. |
| `lane-e-hof-dex-rating.patch` | `cursor/lane-h-postgame` | `d7fedf59` | `test_lane_e_hof_dex_rating` | Not a diff. The file says it is superseded. The three 120-frame dex lines are already in `EndgameStory`. The test dies on a stale name-box row (`RED label moved`). |
| `lane-e-hof-postgame-import.patch` | `cursor/lane-h-postgame` | `d7fedf59` | `test_lane_e_hof_postgame_import` | Does not apply. `lateKantoStory.lua` deliberately leaves `postgameStory` unreferenced. |
| `lane-e-mewtwo-uninstalled.patch` | `cursor/lane-h-postgame` | `d7fedf59` | none | Not a diff. `installEvents` now runs from `PostgameStory.boot` / `ensureRuntime`, not only a Hall-zone continue. |
| `lane-e-cerulean-city-inflate.patch` | `cursor/lane-h-postgame` | `d7fedf59` | none | Not a diff. The departed-tile run inflated Cerulean City (`definition.begin` 12227.6 KiB) without `pd_readcompressed`. |
| `lane-e-pallet-continue.patch` | `cursor/lane-i-device-perf` | `d9d5432f` | `test_lane_e_pallet_continue` | Does not apply. `pallet_town` is already rewritten inside `FieldTravel.normalize`, but not as the table literal the test wants. `SourceActors.settled` is still absent, so this file cannot land that proof. |
