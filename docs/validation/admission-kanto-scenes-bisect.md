# kanto-scenes bisect

HARNESS owns this. Nothing here changes the suite or the scene installer.

The earlier single runs were 27/0 on `b456876f` and 6 of 27 failing on `67c8f0a9`, each failure `not enough memory` at `ceruleanSceneContracts.lua:75`. A git bisect from `b456876f` (good) to `621f3c2b` (assumed bad) named `ada394d1e626702db2de4240a849642e4adb4780` as the first bad commit. That commit changes only `docs/validation/coverage-current.json`. It cannot move the heap.

Repeats on the same machine, one named suite per process, show the outcome is not tied to that commit.

| Commit | Runs | Result |
| --- | --- | --- |
| `b456876f` | 2 | 1 pass (27/0). 1 ready-handshake timeout, boot peak 13010.798 KiB at `error.alive.1`. The suite did not start. |
| `67c8f0a9` | 3 this session, plus the earlier lane failure | 2 pass. 2 fail, both the line 75 out-of-memory, 6 of 27. |
| `ada394d1` | 3 | 1 fail during bisect, then 2 pass. |
| `621f3c2b` | 2 | 2 pass. |

The boot peak that the saved trace does record is `MidgameCatalogExporter.register.end`. Across these runs it stays between 13072.923 and 13075.019 KiB. The failing `67c8f0a9` sample is 13073.894 KiB, inside that spread. `simulator.log` is cut at 24930 bytes on every run, pass or fail, so the trace does not contain the heap at the failing `withScene` allocation. There is no measured heap step at the captured peak that separates a pass from a fail.

The failure is real when it happens, and it still points at `ceruleanSceneContracts.lua:75`. It is not a single commit in `b456876f..621f3c2b`, and it did not reproduce on the current tip in two runs.
