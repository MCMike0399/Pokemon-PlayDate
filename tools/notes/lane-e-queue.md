# Lane E queue

Re-triage against `origin/main` `652f49f8e3bbbd06a4055ca924cc67ae879b8d22`. The proof run is a clean worktree of that SHA. Twenty-one tests, 7.111s, all OK: Cut, the YES/NO box (including the save-screen box), the postgame scene retry, type names, learn/forget boxes, learn/forget sequence, bag ¥, the Hideout spinner, the Champion rematch, and ability-message order. `MallocPoolSize` stayed `16645684`. No `Source/` edit is on `cursor/lane-k-qa`. PR #9 was not touched.

A Source patch stales `docs/validation/coverage-current.json`. Regenerate that snapshot when landing any note that edits `Source/`.

## Ranked

Finish-blockers first.

1. **Open heap.** `cursor/lane-e-departed-tile-heap-f857` `25f65c16ffdd6aa505636241a3624fa50c81e95e` does not change `Source/`. `test_lane_e_departed_tile_registry` on that SHA is red: Viridian Center `definition.begin` grew from 11187.9 KiB to 12079.3 KiB (891.4 KiB) after Mt. Moon 1F, Route 4 and Cerulean. The bound is 96 KiB. The same walk on main `652f49f8` grew from 11189.2 KiB to 12080.6 KiB (891.4 KiB) and the return probe was `tileIndex=held keys=943`. `SourceMaps.tileMetadata` does keep the decoded `tiles.json` catalogue. That table is about 400 KiB of the 891, not the whole 891. `tools/notes/lane-e-departed-tile-registry.patch` stays obsolete (459 KiB when it was applied). `tools/notes/lane-e-departed-tile-heap-fit.patch` reads one tile, drops `tileIndex`, drops imported tile-registry slots, and drops the two cached tileset imagetables. After `git apply` on `652f49f8` the same walk is 11193.1 KiB to 11462.7 KiB (269.6 KiB) with `tileIndex=clear keys=0 imported=0`. `test_lane_e_departed_tile_heap_fit.py` (`test_center_return_names_the_catalogue_and_stays_within_96_kib`) is red on main and still red after the patch, because 269.6 is over 96. The patch does not change `MallocPoolSize`. Regenerate `docs/validation/coverage-current.json` when landing it.

## Already landed

The paired test is green on this tree. `git apply --check` fails, or the note is not a patch.

| Note | Branch | SHA | Test | Reason |
| --- | --- | --- | --- | --- |
| `lane-e-cut.patch` | `origin/main` | `652f49f8` | `test_lane_e_cut.test_hm01_cut_is_a_normal_physical_move` | Green on `652f49f8`. HM01 Cut is a normal physical move in `moveData`. Landed in `5ae17657` / `397661e0`. |
| `lane-e-yes-no-box.patch` | `origin/main` | `652f49f8` | `test_lane_e_yes_no_box` | Green on `652f49f8`, including `test_save_screen_yes_no_stays_at_column_0`. The live box is the pokered tile box. Landed in `53086a69`. |
| `lane-e-postgame-scene-retry.patch` | `origin/main` | `652f49f8` | `test_lane_e_postgame_scene_retry.test_controller_load_retries_the_postgame_scene` | Green on `652f49f8`. Landed with `9013c819`. |
| `lane-e-type-display-names.patch` | `origin/main` | `652f49f8` | `test_lane_e_type_display_names` | Green on `652f49f8`. The Hall card prints `PSYCHIC`. Landed with `6054d2bd`. |
| `lane-e-learn-forget-boxes.patch` | `origin/main` | `652f49f8` | `test_lane_e_learn_forget_boxes` | Green on `652f49f8`. Landed with `6b9818ae`. |
| `lane-e-learn-forget-sequence.patch` | `origin/main` | `652f49f8` | `test_lane_e_learn_forget_sequence` | Green on `652f49f8`. Poof auto-advances. Landed with `6b9818ae`. |
| `lane-e-bag-yen.patch` | `origin/main` | `652f49f8` | `test_lane_e_bag_yen` | Green on `652f49f8`. The bag balance uses the yen tile. Landed with `6bb52b3a`. |
| `lane-e-facility-spinner.patch` | `origin/main` | `652f49f8` | `test_lane_e_spinner_sight` | Green on `652f49f8`. The Hideout spinner flips once per step. Landed with `00a68633`. |
| `lane-e-champion-rematch.patch` | `origin/main` | `652f49f8` | `test_lane_e_champion_rematch` | Green on `652f49f8`. The champion room clears a stale trainer bit before dispatch. Landed with `e967ed45`. |
| `lane-e-ability-message-order.patch` | `origin/main` | `652f49f8` | `test_lane_e_ability_message_order.test_ability_follows_crit_and_effectiveness` | Green on `652f49f8`. Ability lines follow crit and effectiveness. Landed with `4822a398`. |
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
