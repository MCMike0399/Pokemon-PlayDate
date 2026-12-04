# Catalog boot OOM at `dev/catalog.lua:177`

Harness boots die in `VisualCatalog.registerExporter` before `initialize.ready`. The reported line is the `assert` that rethrows the string from `pcall(rows, entry)`. The allocator failure is inside `rows`, during `MidgameCatalogExporter.register`.

Pool is `MallocPoolSize=16645684` (16255.551 KiB). `collectgarbage("count")` is the `heap_kib` column. These boots are revision `83a07419` (lane-k merge of main `b456876f`) with the four-line `story.lua` bounds guard dirty in the worktree. Production `tools/build.py` stages Source without `dev/`, and `Source/main.lua` does not import the catalog. The failure is the harness import of `dev/midgameCatalogExporter` from `tools/harness/dev_imports.lua`.

## Heap at the failure

Failed session `ce9d49d4a1eb47ff9211e4cc8819fced` (`/tmp/lane-k-elevator-fix`, ready handshake timed out). Boot trace columns are sequence, phase, clock_ms, since_yield_ms, phase_ms, heap_kib, observed_peak_kib.

| sequence | phase | clock_ms | heap_kib | peak_kib |
| --- | --- | ---: | ---: | ---: |
| 64 | `VermilionCatalogExporter.register.begin` | 1456 | 10258.809 | 10689.623 |
| 66 | `VermilionCatalogExporter.register.end` | 1599 | 12066.514 | 12066.514 |
| 67 | `MidgameCatalogExporter.register.begin` | 1600 | 12067.627 | 12067.627 |
| 257 | `initialize.yield` | 8472 | 12680.339 | 12893.596 |
| 258 | `error.dev/catalog.lua:177: not enough memory` | 8602 | **13024.088** | **13024.088** |
| 259 | `error.alive.1` | 8603 | 13039.029 | 13039.029 |
| 260 | `error.alive.30` | 9531 | 12156.513 | 13039.029 |

The failing step ran 107 ms after the last yield and added 343.749 KiB (12680.339 → 13024.088). From `MidgameCatalogExporter.register.begin` the lua heap grew 956.461 KiB. Lua-reported headroom against the pool at the error was 3231.463 KiB (16255.551 − 13024.088). After the error handler, a collection dropped the live set to 12156.513 KiB, so 882.516 KiB of that attempt (13039.029 − 12156.513) was garbage.

The same line failed the boot before that one. Session `a454ad31e7584abf86abb4b87736002f` (`/tmp/lane-k-elevator-fix-2`): `MidgameCatalogExporter.register.begin` at 12067.285 KiB, then `error.dev/catalog.lua:177: not enough memory` at clock 8112 ms, heap **13023.347** KiB, peak 13023.347 KiB.

The next boot of the same bundle finished the call. Session `0ce93da86ff3457a96b86d2aa488297e` (`/tmp/lane-k-elevator-fix-3`, outcome ok): `MidgameCatalogExporter.register.end` at clock 8552 ms, heap **13091.074** KiB, peak 13091.074 KiB. That is 66.986 KiB above the first failure. The following mark, `KantoScenes.install.begin`, is 10507.739 KiB.

## What it allocates

`VisualCatalog.registerExporter` (`Source/dev/catalog.lua:168-177`) checks the protocol, sets `registering`, and runs `rows`. `rows` (`catalog.lua:144-166`) calls `record.inventory()`, requires a dense `images` array of at most 16384 slots, builds a path set, then `copyImageList` (`catalog.lua:133-142`). That copy writes a detached `Party._primitive` row and nils the source row, with `collectgarbage("collect")` every 256 rows. The comment at `catalog.lua:29-31` records the pool limit behind that shape: a dense Lua array cannot grow past 8192 slots, because the next size is one 16384-slot vector.

The exporter in flight is midgame. Its `register` (`Source/dev/midgameCatalogExporter.lua:266`) marks `MidgameCatalogExporter.register.begin`, builds the tile and actor tables, and passes `MidgameCatalogExporter.inventory` to `registerExporter`. `inventory` (`midgameCatalogExporter.lua:137`) calls `collectActors` (each of the 106 package maps is decoded and dropped, with a full collection between maps) and then allocates the declaration:

- 106 maps (`midgameEast` 43, `midgameSouth` 42, `midgameSaffron` 21) × 5 image-row tables (`terrain`, `viewport`, `collision`, `actors`, `events`) = 530 rows. `GameBootstrap.yieldIfDue` inside that loop is the `initialize.yield` marks between register.begin and the error.
- 15 midgame-owned strips × 5 rows (image, mask, white, black, texture) and 57 owned frames × 5 rows.
- one 5-row group per directional pose, plus two rows per new imported tile, plus the unidentified-ghost and field-gear rows when those maps are present.

`register` has already called `collectActors` once before `rows` calls `inventory`, which calls it again. Vermilion's inventory returns a single `{path = "vermilion-registration.png", ...}` row while `VisualCatalog.registering()` is true (`vermilionCatalogExporter.lua:79-81`), which is why that exporter's `register.end` is in the same trace at 12066.514 KiB. Midgame's inventory builds the full list during the check.

The image list itself stays far under the 8192-slot vector. The refused allocation is the one that does not fit beside the live set already at 12.7–13.0 MiB. Two boots refused it at 13023.347 and 13024.088 KiB. The third satisfied the same registration at 13091.074 KiB. This note does not add a lane-e patch or a red product test: the call completes when that block fits, and the production bundle does not load this module.
