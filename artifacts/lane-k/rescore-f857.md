# Rescore against main 652f49f8

ls-remote at the run:

- `main` was `652f49f8e3bbbd06a4055ca924cc67ae879b8d22`. It has since moved to `6751d432bd40abc0e30f9d0298ac50e4ceeb8511` (YES/NO rows and the Hall rematch commit). The scores below are against `652f49f8`.
- `cursor/lane-h-postgame-step2-f857` `69cab7f653db78367e50c37b1aad858cf107c825`
- `cursor/lane-k-gap-moves-f857` `a5bde19745923c0896427ffc1a33e87aa249876e`
- `cursor/lane-e-departed-tile-heap-f857` `25f65c16ffdd6aa505636241a3624fa50c81e95e`

`MallocPoolSize` stayed `16645684`. No `Source/` edit was made on `cursor/lane-k-qa`. PR #9 was not touched.

## Verdict

**H `69cab7f6`: no device go.** The host suite does not show a product failure that is green on main. The required device suites did not finish.

**gap-moves `a5bde197`: no device go.** Same host result. The required device suites did not finish.

Neither branch changes the LINK CABLE price, the empty-sale return, the unbound-cave setup, or the four battle-rewards-v1 tests. Those files match main.

## Host

| Tree | Tests | Time | Fail | Error | Skip |
| --- | --- | --- | --- | --- | --- |
| main `652f49f8` | 1589 | 1496.622s | 46 | 54 | 11 |
| H `69cab7f6` | 1588 | 1070.910s | 44 | 53 | 11 |
| gap `a5bde197` | 1587 | 1317.182s | 43 | 52 | 11 |

Red only on H: `test_lane_e_fly_contract.FlyContractTest.test_fly_visited_cities_stays_under_the_pool`. The assertion is `ready handshake timed out`. It was green on main in the same pass. That is the simulator handshake, not a fly-product failure. Re-run it when the simulator is idle before treating it as a branch regression.

Red on main and green on H:

- `test_lane_e_party_status_type.PartyStatusTypeTests.test_stats_page_draws_type1` — `partyState.lua:1: attempt to call a nil value (global 'import')` on main. Green on H.
- Three more main-only names are `ready handshake timed out`: the battle intro mid-slide, the live Viridian city switch, and the Cerulean harness snapshots.

Red only on gap, both `ready handshake timed out`:

- `test_lane_e_fly_memory.FlyMemoryTest.test_viridian_fly_to_fuchsia_stays_under_budget`
- `test_lane_e_hof_continue_releases_hall.HallContinueReleaseTest.test_hall_continue_matches_pallet_and_walks_four`

Red on main and green on gap are the same class of handshake timeout, plus `test_lane_e_battle_review.LaneEBattleReviewTest.test_steel_against_grass_poison_is_neutral`. On main that test errors with `FileNotFoundError` for `/home/ubuntu/Developer/Pokemon-PlayDate-env/pokered/data/moves/moves.asm`. Gap's copy of the test is the one that was edited. It is not a battle-rules regression.

The shared host reds (generator pins, credits fidelity, `import` nil on data tests, and the rest of the 90-plus) fail on main as well.

## Device

The no-argument `contracts` catalog did not produce a suite score:

- main: `runtime error: not enough memory` (`/tmp/rescore-dev-main`)
- gap: `runtime error: not enough memory`
- H: `ready handshake timed out`

The reply did not carry a suite list. This is not the earlier 81 green / 52 red figure, and that figure was not reproduced. `battle-rewards-v1` and H's 41 postgame contracts are registered late, so they were not reached. They were not re-run as separate commands after the catalog died.

Source identity, checked against main on both branches:

- LINK CABLE is `price` 2100 and `sellPrice` 1050 in `Source/data/items.lua`.
- An empty sale list returns to shop mode. After the last potion, A returns to browse, and the next A (CANCEL) returns to phase `mode` (`Source/dev/shopContracts.lua`).
- The unbound cave uses `PewterWorld.isolated("MtMoon1F", { terrainFixture = true })` (`Source/dev/caveEncounterContracts.lua`). It does not use `Zone.fromMapDefinition`.
- The four `battle-rewards-v1` tests in `Source/dev/rewardContracts.lua` are the same text on main, H, and gap.

## Departed-tile heap

`test_lane_e_departed_tile_registry` on `25f65c16` is **not green**. The completed run grew from 11187.9 KiB to 12079.3 KiB (891.4 KiB). An earlier attempt on that branch was only a ready-handshake timeout and is not the measurement.

On main `652f49f8` the same walk grew from 11189.2 KiB to 12080.6 KiB (891.4 KiB). The return probe was `tileIndex=held keys=943`. The first visit was `tileIndex=clear keys=0`. That confirms `SourceMaps.tileIndex` still holds the decoded `tiles.json` catalogue at the return.

`tools/notes/lane-e-departed-tile-heap-fit.patch` drops that catalogue, the imported tile-registry entries, and the two cached tileset imagetables. `git apply --check` is plain, without `--3way`. After apply, the clean test measured 11193.1 KiB to 11462.7 KiB (269.6 KiB) with `tileIndex=clear keys=0 tileCache=0 imported=0`. The catalogue is about 400 KiB of the 891. The patch does not fit the 96 KiB bound, so `test_center_return_names_the_catalogue_and_stays_within_96_kib` stays red. `MallocPoolSize` is not in the patch.

Releasing the city NPC sprites (the return had 18 NPC sets against 4 at the first visit) is not in the patch. Doing that stopped the next zone between `art.end` and `zone.begin`.
