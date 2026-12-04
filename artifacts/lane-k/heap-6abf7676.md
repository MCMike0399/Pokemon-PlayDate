# Heap on main 6abf7676

`origin/main` is `6abf7676d655b68fe2073d431b2a8db6180e3aa9`. That tip includes `5077fbe5` ("Drop each score chunk after its notes are decoded."). `MallocPoolSize` stayed `16645684`. No `Source/` edit is in this note. The walk is Viridian Center, Mt. Moon 1F, Route 4, Cerulean City, then Viridian Center (`kanto_viridian_center` entry 7,4 facing right, Squirtle level 5, seed 1, encounters off). The mark is `collectgarbage("count")` at `map.<Name>.definition.begin`.

## Center return

Uninstrumented walk, outcome ok. Viridian Center `definition.begin` grew from 11171.998 KiB to 11235.973 KiB. **Total growth is 63.975 KiB**, inside the 96 KiB bound.

| Mark | Heap KiB | Since first Center |
| --- | ---: | ---: |
| Viridian Center | 11172.0 | 0 |
| Mt. Moon 1F | 11194.3 | +22.3 |
| Route 4 | 11235.1 | +63.1 |
| Cerulean City | 11229.6 | +57.6 |
| Viridian Center return | 11236.0 | +64.0 |

`tools/tests/test_lane_e_departed_tile_registry.py` is not on this tip. The landed successor is `tools/tests/test_lane_e_departed_tile_heap.py` `test_return_to_the_center_stays_within_96_kib`. That unittest passed. The same walk measured above is 63.975 KiB.

`tools/tests/test_lane_e_departed_tile_heap_fit.py` `test_center_return_names_the_catalogue_and_stays_within_96_kib` is the lane-k center-return test. One invocation died before ready (`dev/catalog.lua:177: not enough memory`). The next boot of that same test body finished with outcome ok: 11172.525 KiB to 11236.004 KiB (63.479 KiB), `tileIndex=clear keys=0 tileCache=0 imported=0`. That is inside 96 KiB.

## Retainers still live

`5077fbe5` loads each score with `playdate.file.load` and drops the function after the notes are copied. At the return mark, playing `pokecenter`, `dungeon3`, `routes3`, and `cities2` again and then `KantoSynth.unloadAll` kept 0.1, -0.1, -0.0, and -0.1 KiB. The four `file.run` caches from `78e6344a` (17.3, 56.2, 20.1, 16.9, sum 110.5) are not still live. 174.393 minus 63.975 is 110.4 KiB.

KiB still present at each `definition.begin` (table estimate on a second walk whose growth was 63.480):

| module / field | Center | Moon 1F | Route 4 | Cerulean | Return |
| --- | ---: | ---: | ---: | ---: | ---: |
| `SourceMaps.catalogueHead` | 0 | 1.2 | 1.2 | 1.2 | 1.2 |
| `WorldTiles.tonePolicy` | 0 | 0.3 | 0.3 | 0.3 | 0.3 |
| `session.currentActors` | 0.2 | 0.2 | 2.4 | 0.7 | 1.9 |

`tileText` and `tileCache` were nil at every mark. Those three fields are about 3 KiB at the return. About 60 KiB of the 63.975 KiB growth is not one of those fields. On `78e6344a` that same unnamed residue was what remained after the four score chunks (music silenced left 35.335 KiB, and another 28.6 KiB of the music-on growth was not a chunk).

## Comprehensive catalog

`Source/dev/comprehensiveCatalogContracts.lua` is the same file on `6751d432` and `6abf7676`. The suite is `contracts comprehensive-catalog`. Both completed runs scored 4 passed and 3 failed. Neither log contains `malloc(184336)`. The three reds are already on `6751d432`.

| Test | `6751d432` | `6abf7676` |
| --- | --- | --- |
| Full inventory declares original1635 and859 additions with all8 unvisited maps | red, `not enough memory` | red, `not enough memory` |
| Named exporter protocol rejects invalid sparse unsafe and duplicate inventory | red, `not enough memory` at `comprehensiveCatalogContracts.lua:16` | red, same |
| Writer rejects missing undeclared and duplicate paths before accepting a report | pass | pass |
| Faulting exporter restores supported live world palette LRU RNG and actor state | pass | pass |
| Durable mon held-item bag existing flags and nested actor values are observed and restored | pass | pass |
| Exact sprite cadence matches real PewterSprites standing walk flip API in every direction | pass | pass |
| Two859-image native inventories cover visit eviction allocations for strict host RGBA comparison | red, `not enough memory` at `comprehensiveCatalogContracts.lua:160` | red, same |

Scored heap was 10780.862 KiB on `6751d432` (36.9 s, first boot) and 10759.603 KiB on `6abf7676` (48.4 s). Two earlier `6abf7676` boots died before ready at `dev/catalog.lua:177: not enough memory` and did not score the suite.
