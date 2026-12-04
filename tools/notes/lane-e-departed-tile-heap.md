# Departed-tile heap: the strong tile catalogue

The Viridian Center return is still about 892 KiB above the first visit. The bound is 96 KiB. `tools/tests/test_lane_e_departed_tile_heap.py` is that walk and it fails. Do not land `tools/notes/lane-e-departed-tile-registry.patch`. It releases registry keys and preloads every score so the sample moves, and the Center was still 459 KiB over the bound with it applied. This note does not change the registry.

## What the device measured

`MallocPoolSize` was `16645684`. The walk is the Viridian Center, Mt. Moon 1F, Route 4, Cerulean City, and the Center again. `definition.begin` is the `collectgarbage("collect")` at the start of `SourceMaps.createZone`, before the destination is decoded. `releaseDepartingWorld` has already dropped the view, the retained runtime definitions, the tile-grid cache, the imported zones, and the score tables.

The uninstrumented test measured the Center at 11187.3 KiB, then 12078.8 KiB on the return: 891.4 KiB. Lane K measured the same walk at 925 KiB (11162.9 to 12088.3) on an earlier tree. A second lap is not required.

An instrumented walk on the same source, with counters removed afterward, read the heap after each release and estimated the locals `releaseDepartingWorld` does not name:

| mark | Lua KiB | imported zones | `tileIndex` estimate |
| --- | ---: | ---: | ---: |
| Center, first | 11202.4 | 0 | 0 |
| Mt. Moon 1F | 11716.8 | 0 | 592.9 |
| Route 4 | 12096.3 | 0 | 592.9 |
| Cerulean City | 12233.3 | 0 | 592.9 |
| Center, return | 12094.0 | 0 | 592.9 |

`tiles.json` is 199271 bytes on disk. `tileMetadata` decodes it on the first lookup and stores `record.tiles` in the local `tileIndex`. That local is not a global, which is why a walk of `_G` does not see it. The 592.9 KiB figure is a depth-3 table estimate (64 bytes per table plus string bytes), so the real Lua cost of the decoded catalogue is at least that and is the bulk of the 892 KiB.

These are not the residue:

- Imported zones are already gone at every `definition.begin` (`zones=0`).
- `compact` and the tile-grid cache are nil at those marks.
- The manifest is 199.7 KiB and is already live at the first Center mark, so it is not part of the growth.
- A 32×32 image userdata is 0.094 KiB of Lua. The 122 cached images are about 11 KiB.
- Shade-grid strings for those 122 keys are 31232 bytes.
- `playdate.file.run("audio/score/pokecenter")` raises the heap 77.0 KiB and keeps 17.3 KiB after `KantoScores.pokecenter` is cleared and a full collect runs. Four beds are about 70 KiB, not 892.

## Proposed fix

Drop the strong catalogue. `tileMetadata` should read the one key it was asked for and leave `tileIndex` nil, the same way `SourceMaps.directTiles` reads one grid from a prefix of `tile-grids.json` instead of retaining all 944 grids beside the Zone. `releaseDepartingWorld` should also nil `tileIndex` if a caller still needs the whole table for one load. The next map then decodes metadata into a hole the previous catalogue no longer occupies.

Do not release registry keys to chase this number. The keys are the 31 KiB of grids. Do not preload every score to move the floor; a departed bed should be loaded with a chunk that can be collected, which is the 17 KiB remainder, not this bug.
