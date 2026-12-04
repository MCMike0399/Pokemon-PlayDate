# Charmander postgame smoke

Main `6751d432` is an ancestor of this branch. The Simulator sessions used the journey profile, `MallocPoolSize` `16645684`, and real button presses. No `Source/` edits.

## Save hash

`git ls-remote` shows `db0f4bb3207cad5d04b33ef5e57dee5f4c7ca3bc` as `refs/heads/cursor/lane-i-device-perf`. The file at that commit, `artifacts/lane-i/charmander-seq512-adventure.b.json`, is 28655 bytes and sha256 `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282`. **Hash verified.** Envelope sequence 512, Hall of Fame `(5, 2)` facing up, checkpoint Pallet `(3, 17)` facing up, starter Charmander, two Hall of Fame teams, `TOGGLE_CERULEAN_CAVE_GUY` true.

## Verdicts

| Check | Verdict | Evidence |
| --- | --- | --- |
| 1. Hall continue leaves the Hall | **Pass.** Zone `kanto_pallet_town` / `pokered:PALLET_TOWN`, player `(5, 6)` facing down, settled. Checkpoint stays Pallet `(3, 17)` facing up. `(5, 6)` down is the fly warp in `data/maps/special_warps.asm` `.PalletTown`. | `pallet-continue.png` (sha256 `f65ab8b5354eab4b0be29299d30a4e718de33d221c9f0129b14f6b13a29e322f`). Clip `pallet-continue-01.png` through `pallet-continue-16.png`. |
| 2. Cerulean Cave guard is gone | **Hide is set. The entrance tile was not reached.** After Continue, and again in the sequence 513 save, `TOGGLE_CERULEAN_CAVE_GUY` is true. `LateKantoStory.actorMetadata` hides `pokered:CERULEAN_CITY:objects:10` while that flag is true. The 13-tile plaza that holds the guard `(4, 12)` and the cave door `(4, 11)` does not meet the streets entered from Route 4 `(89, 10)` / `(89, 11)`. The only land seam into the plaza is Route 4 `(89, 4)`, east of the one-way ledge at `(60, 4)`. `tools/tests/test_lane_k_route4_exit.py` already requires that eastbound step to stay solid, matching pret/pokered `af519899`. The plaza's water touches only the plaza, and Route 4's pond has no passable shore. | Live snapshot and sequence 513 `questFlags`. |
| 3. Enter Cerulean Cave 1F | **Not entered.** The door is in that same plaza. The port's feet, ledges, and connections match the pokered block map, so there is no walk or surf from the Pallet continue tile onto the door. No debug warp was used. | Same graph as check 2. |
| 4. Postgame save and reload returns to the saved tile | **Pass.** After four steps east, SAVE wrote sequence 513 at Pallet `(9, 6)` facing right (29072 bytes, sha256 `8d03c1c2c4d4d1404447548258d782980987db0a02a7e3e31b2539daa92e0cc3`). A new process seeded with that file continued to the same tile, settled, facing right. The checkpoint stayed `(3, 17)` up and the cave flag stayed true. | `pallet-before-save.png`, `save-menu.png`, `save-confirm.png` (cursor on YES, 8 badges, Pokédex 13, time 7:44), `save-done.png`, `reload-pallet.png` (sha256 `54476a63e767d951b9a823f354302848cbd2de8e96365ce1fd077183c36c3798`). Clip `reload-pallet-01.png` through `reload-pallet-12.png`. |

No `tools/notes/lane-e-*` note and no new test. Checks 2 and 3 stop where pokered's Route 4 ledge and the Cerulean plaza stop. A test that required a path onto the door would disagree with `test_lane_k_route4_exit.py`.

The earlier frames in this folder were the Hall fixture, not sequence 512. Those bytes are replaced by the frames above.
