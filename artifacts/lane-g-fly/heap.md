# Fly heap, one Simulator session

`MallocPoolSize` stayed `16645684`. The guard in this table is `9 * 1024` = **9216 KiB**, the same `collectgarbage("count")` comparison `BootTrace.checkGuard` uses. `BootTrace.mark` writes that count into `boot-trace.tsv` at `map.<City>.zone.end`. The shot column is a second `collectgarbage("count")` a few frames later, from the harness settled snapshot on the landing `shot`.

One process, no reboot. Every flight was the party menu: B, A, A, A, down to the city, A, down, A, A. Arrival tiles are the Fly list in `Source/data/fieldTravel.json`. Peak is `observed_peak_kib` from the same trace. It stopped rising at Vermilion.

Lane J sequence 1027 is not in `origin/cursor/lane-j-squirtle` (`artifacts/lane-j/saves` there is only `route6-bird`) and it is not on this machine. The champion save from the credits run has an empty `fieldTravel.visited` and no Fly. This session started on Pallet with the intro skipped, the Thunder Badge, and a level 65 Blastoise that knows Fly. The eleven Fly cities were marked visited with the test's `visitfly` command, and that inject was removed before this commit.

| # | City | zone.end KiB | shot KiB | peak KiB | tile | over 9216 |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 0 | Pallet (start) | 12257.828 | 12951.571 | 13010.343 | 5, 6 | yes |
| 1 | Viridian | 13080.587 | 13055.535 | 13091.246 | 23, 26 | yes |
| 2 | Pewter | 13107.747 | 13003.588 | 13107.747 | 13, 26 | yes |
| 3 | Cerulean | 12671.761 | 13040.039 | 13107.747 | 19, 18 | yes |
| 4 | Lavender | 12945.575 | 13358.554 | 13107.747 | 3, 6 | yes |
| 5 | Vermilion | 13456.534 | 13212.394 | 13456.534 | 11, 4 | yes |
| 6 | Celadon | 13273.374 | 13313.757 | 13456.534 | 41, 10 | yes |
| 7 | Fuchsia | 13133.152 | 13367.848 | 13456.534 | 19, 28 | yes |
| 8 | Cinnabar | 13082.032 | 13128.759 | 13456.534 | 11, 12 | yes |
| 9 | Indigo | 12717.423 | 13051.213 | 13456.534 | 9, 6 | yes |
| 10 | Saffron | 13104.359 | 13388.294 | 13456.534 | 9, 30 | yes |
| 11 | Pallet (return) | 12964.754 | 13214.144 | 13456.534 | 5, 6 | yes |

Every landing is above 9216 KiB. The highest `zone.end` is Vermilion at 13456.534 KiB, under the 14000 KiB boot budget. Cerulean is the lowest city landing after the opening Pallet. The peak did not rise on Celadon or on any later flight.

`land-pallet.png` is the flight home. The opening Pallet shot used the same name and was overwritten. `menu-cerulean.png` and `menu-celadon.png` are the Fly list with the cursor on that city, still standing in the previous town. `fly-cities.mp4` holds those frames.

The session's only `not enough memory` is tick 883, on the last `wait`, after the Pallet return shot at tick 878 (player at 5, 6). `Harness.afterFrame` then calls `finish`, and `finish` calls `loadSpilledEntries`, which decodes every command snapshot back into the live heap and publishes `result.json`. That file was never written.
