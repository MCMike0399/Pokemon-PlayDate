# Charmander postgame smoke

Main `6751d432` is an ancestor of this branch. The Simulator sessions used the journey profile, `MallocPoolSize` `16645684`, and real button presses. No `Source/` edits.

## Save hash

`git ls-remote` shows `db0f4bb3207cad5d04b33ef5e57dee5f4c7ca3bc` as `refs/heads/cursor/lane-i-device-perf`. The file at that commit, `artifacts/lane-i/charmander-seq512-adventure.b.json`, is 28655 bytes and sha256 `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282`. **Hash verified.** Envelope sequence 512, Hall of Fame `(5, 2)` facing up, checkpoint Pallet `(3, 17)` facing up, starter Charmander, two Hall of Fame teams, `TOGGLE_CERULEAN_CAVE_GUY` true.

## Verdicts

| Check | Verdict | Evidence |
| --- | --- | --- |
| 1. Hall continue leaves the Hall | **Pass.** Zone `kanto_pallet_town` / `pokered:PALLET_TOWN`, player `(5, 6)` facing down, settled. Checkpoint stays Pallet `(3, 17)` facing up. `(5, 6)` down is the fly warp in `data/maps/special_warps.asm` `.PalletTown`. | `pallet-continue.png` (sha256 `f65ab8b5354eab4b0be29299d30a4e718de33d221c9f0129b14f6b13a29e322f`). Clip `pallet-continue-01.png` through `pallet-continue-16.png`. |
| 2. Cerulean Cave guard is gone | **Pass.** From the sequence 513 save, the walk went Pallet, Route 1, Viridian, the forest, Pewter, Route 3, Route 4, Mt. Moon, Cerulean, and up to Nugget Bridge. Lapras already knew Surf, so HM03 stayed in the bag. On Route 24 `(5, 31)` facing down, the party menu Surf on Lapras stepped onto the water at `(5, 32)`. Surfing south crossed into Cerulean at `(15, 0)` and landed at `(5, 12)`. One step left stood on the guard tile `(4, 12)`. `TOGGLE_CERULEAN_CAVE_GUY` stayed true. The live npc list has no `pokered:CERULEAN_CITY:objects:10`, and the frame shows the door with nobody standing on it. | `route24-shore.png` (sha256 `c7d7a8145d1b4e8910988d602abba85c4d0b5151f5304c9b8413b901535d7ea5`), `surf-board.png`, `cerulean-water.png`, `guard-tile.png` (sha256 `706fe82beeb4a52195873e00207ec5036099f87c2d9ddccbfb9052658a7baf3b`). Clips `route24-shore-01.png` through `route24-shore-08.png` and `guard-tile-01.png` through `guard-tile-10.png`. |
| 3. Enter Cerulean Cave 1F | **Pass.** From `(4, 12)`, one step up took the door. The zone is `kanto_cerulean_cave_1f` / `pokered:CERULEAN_CAVE_1F`, player `(24, 17)` facing up, settled. That is warp 1 of Cerulean Cave 1F. | `cave-1f.png` (sha256 `b9b8dee028cf139135c9606a7d173bf31299c6be26596929d5e5524fc9d86140`). Clip `cave-1f-01.png` through `cave-1f-10.png`. |
| 4. Postgame save and reload returns to the saved tile | **Pass.** After four steps east, SAVE wrote sequence 513 at Pallet `(9, 6)` facing right (29072 bytes, sha256 `8d03c1c2c4d4d1404447548258d782980987db0a02a7e3e31b2539daa92e0cc3`). A new process seeded with that file continued to the same tile, settled, facing right. The checkpoint stayed `(3, 17)` up and the cave flag stayed true. | `pallet-before-save.png`, `save-menu.png`, `save-confirm.png` (cursor on YES, 8 badges, Pokédex 13, time 7:44), `save-done.png`, `reload-pallet.png` (sha256 `54476a63e767d951b9a823f354302848cbd2de8e96365ce1fd077183c36c3798`). Clip `reload-pallet-01.png` through `reload-pallet-12.png`. |

No `tools/notes/lane-e-*` note and no new test. The guard object is absent and the door enters the cave. Lapras already knew Surf. Nobody in the party knew Fly, so the route was the walk Lane H used: Pallet through Mt. Moon to Route 24, then Surf.

After the cave snapshot was recorded, the Simulator reported `not enough memory` while publishing the aggregated command log. Every command in that log, including the cave snapshot, had already completed with status ok.

The earlier frames in this folder were the Hall fixture, not sequence 512. Those bytes are replaced by the frames above.

## Mewtwo at Cerulean Cave B1F

Main `6abf7676` is merged. The session is the sequence 513 save from check 4: Pallet `(9, 6)` facing right, sha256 `8d03c1c2c4d4d1404447548258d782980987db0a02a7e3e31b2539daa92e0cc3`. `MallocPoolSize` is `16645684`. Journey profile, real button presses.

`EVENT_BEAT_MEWTWO` is true. This port has no `TOGGLE_MEWTWO` flag. Mewtwo is already party slot 5, level 70, 234 HP, moves Swift, Psychic, Barrier, and Recover. No catch was attempted, and no battle was started.

| Check | Verdict | Evidence |
| --- | --- | --- |
| Mewtwo's object is absent at B1F `(27, 13)` | **Not reached.** Continue never opened the save, so the walk did not start. | `mewtwo-continue-blocked.png` (sha256 `d4e04f7e750c544d5e250112539fc4287b4cf40b70691f603eef8ade57a88cb2`). Clip `mewtwo-continue-blocked-01.png` through `mewtwo-continue-blocked-08.png`. |
| Save and reload on that tile, party still has Mewtwo | **Not reached.** The title stays on the message and the overworld never loads. | Same frame. |

Continue returns `cannot-install-session`. `CeruleanContent.installArt` asserts `source actor art replaced` at `Source/data/ceruleanContent.lua:303`. `releaseDepartedStrips` clears the shared rendered cache and deletes only `cerulean_` keys. `EndgameStory.prepareArt` publishes unmapped actors through that cache under `endgame_` keys. Pallet's Oak is `SPRITE_OAK` (`data/endgame/visual.json`), so the key is `endgame_sprite_oak`. The first Pallet build stores it. The continue rebuild releases the cache, leaves the sprite table, and the second `installArt` aborts. The title shows "The save could not be opened."

The handoff is `tools/notes/lane-e-departed-sprite-release.patch`. `tools/tests/test_lane_e_departed_sprite_release.py` fails on this tree with that assert. The patch applies with `git apply --check`, and the same probe prints `departed-sprites-reinstalled` on a patched temp tree. No `Source/` edits.
