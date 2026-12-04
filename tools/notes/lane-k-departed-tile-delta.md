# Departed-tile retainers on 78e6344a

Read-only walk of `cursor/lane-e-departed-tile-fix-f857` at `78e6344a485a9b06b4bf222918434f939c89d5ac` ("Release departed map caches before the next city is decoded."). `ls-remote` matched that tip. Nothing was pushed there, and this note does not change `Source/`. `MallocPoolSize` stayed `16645684`.

The walk is Viridian Center, Mt. Moon 1F, Route 4, Cerulean City, then Viridian Center again (`kanto_viridian_center` entry 7,4 facing right, Squirtle level 5, seed 1, encounters off). The measurement is `collectgarbage("count")` at `map.<Name>.definition.begin`, after `releaseDepartingWorld` and before the destination is decoded.

## Growth

`test_lane_e_departed_tile_heap` on that tip fails the 96 KiB bound. Viridian Center `definition.begin` grew from 11187.317 KiB to 11361.710 KiB, **174.393 KiB** (the assertion prints 174.4). Outcome was ok; the test is red only because 174.4 is over 96.

An instrumented copy of the same walk (growth 173.9 KiB, about 10 KiB of probe noise against the clean 174.4) puts the heap at each `definition.begin`:

| Mark | Heap KiB | Since first Center |
| --- | ---: | ---: |
| Viridian Center | 11196.8 | 0 |
| Mt. Moon 1F | 11236.5 | +39.7 |
| Route 4 | 11333.3 | +136.5 |
| Cerulean City | 11348.0 | +151.2 |
| Viridian Center return | 11370.7 | +173.9 |

## Retainers still live

`KantoSynth.unloadAll` already nils `KantoScores` and `KantoPacked` before the next `definition.begin`. The note tables do not survive. What survives is the `playdate.file.run` chunk cache inside `audio/engine.lua` (`ensureScore` runs `audio/score/<name>`). There is no cache-clear API, and `debug` is nil in the simulator, so the cache is not a Lua field. A second `file.run` of `audio/score/dungeon3` kept 0.0 KiB: the cache does not stack.

Beds, from `Source/audio/events.lua`: Viridian Center `pokecenter`, Mt. Moon 1F `dungeon3`, Route 4 `routes3`, Cerulean `cities2`. Music starts after that map's `definition.begin`, so the cache shows up at the next mark. KiB below are what remained after the notes table was cleared. `loaded` (notes table still held) was 76.1, 253.5, 89.0, and 74.0; those peaks are gone by the next mark.

| module / field | Center | Moon 1F | Route 4 | Cerulean | Return |
| --- | ---: | ---: | ---: | ---: | ---: |
| `audio/engine.lua` `file.run` `audio/score/pokecenter` | 0 | 17.3 | 17.3 | 17.3 | 17.3 |
| `audio/engine.lua` `file.run` `audio/score/dungeon3` | 0 | 0 | 56.2 | 56.2 | 56.2 |
| `audio/engine.lua` `file.run` `audio/score/routes3` | 0 | 0 | 0 | 20.1 | 20.1 |
| `audio/engine.lua` `file.run` `audio/score/cities2` | 0 | 0 | 0 | 0 | 16.9 |
| `SourceMaps.catalogueHead` | 0 | 1.5 | 1.5 | 1.5 | 1.5 |
| `WorldTiles.tonePolicy` | 0 | 0.6 | 0.6 | 0.6 | 0.6 |
| `session.currentActors` | 0 | 0 | 4.8 | 1.3 | 3.8 |

The four score caches sum to 110.5 KiB at the return. `catalogueHead` and `tonePolicy` are estimates of fields that are absent at the first Center and still present at the return. `session.currentActors` estimates 3.8 KiB at the return; nilling that field and collecting dropped 0.0, so the estimate counts shared objects.

## Not the remainder

Exclusive collects at the return, after the releases on this tip, were about 0 for the objects that release already drops: `FieldMoves` 0.0, `FieldEncounters` 0.0, `SliceSprites` 0.0, `ImportedMaps.tileIndex` 0.0, sprite list 0, `FieldMoveState` 0.7. `ImportedMaps.byID` returned to 73.7 KiB, the same size as the first Center. No bitmap at or above 1 KiB was reachable from the world, the active view, or `playdate.graphics` at a `definition.begin`.

These are large and flat across both Center marks, so they are boot-resident, not the 174.4: `SourceMaps.manifest` 115.9 (the whole `SourceMaps` drop was 171.6 absolute), `SourceEvents` 314.1 absolute with the same package sizes at both visits, `zoneRegistry` 52.2, `FieldGearArt` 21.6. `KantoSynth` (voices, layers, rendered samples, waveforms, and the score globals) dropped 0.8. `audio/routes` was already resident at the first mark (`file.run` kept 0.0).

## What the named rows do not cover

Stubbing `KantoSynth.music` to return before it plays, then restoring `Source/audio/engine.lua`, made the same test pass: 11152.394 KiB to 11187.729 KiB, growth **35.335 KiB**. That 35.3 KiB is still live with every bed silenced, and it is not a named module field.

174.393 minus 35.335 is 139.1 KiB that disappears when the beds are not played. The four measured caches are 110.5 of that. The other **28.6 KiB** of the music-on growth was not pinned to a single file. `audio/packed` kept 5.6 KiB when `file.run` on its own at the first Center; the raw-note beds do not call `bind`, so that 5.6 is not counted in the walk. `KantoSynth`'s reachable Lua state at the return is the 0.8 KiB drop above.
