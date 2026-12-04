# Charmander postgame smoke

Main `6751d432` is an ancestor of this branch. The Simulator session ran on `b9f42f4a` with the journey profile, `MallocPoolSize` `16645684`, and real A presses. No `Source/` edits.

## Save hash

| File | Expected | Result |
| --- | --- | --- |
| `adventure.b.json` sequence 512 | sha256 `5d299290dde5c5d24b835cf4a83e3a96f72529616bd5f44cbb4e52a06c950282`, 28655 bytes, on `cursor/lane-i-device-perf` `e518d343` | **Not verified.** Those bytes are not in this checkout, the user store, or this agent's store. `docs/validation/lane-i-progress.md` on `e518d343` names the copy as `/cursor/stores/self/artifacts/lane-i/charmander-8/saves/seq-512/`. That store is not mounted here. The sibling `adventure.a.json` sequence 511 (`957dba2d…`) is absent for the same reason. |

The continue below is the committed Hall fixture `tools/tests/fixtures/lane-h-hall-continue-8e72131f.json`, sha256 `8e72131fa1b88f59d3192a82a2e2d3da856ccf3b725b6860ccc69dcbc95d1cc1`, 3343 bytes. It is a Hall of Fame save with one team (Blastoise 65) and `TOGGLE_CERULEAN_CAVE_GUY` set. It is not sequence 512 and not the Charmander party.

## Verdicts

| Check | Verdict | Evidence |
| --- | --- | --- |
| 1. Hall continue leaves the Hall | **Observed on the Hall fixture.** After Continue, the live zone is `kanto_pallet_town` / `pokered:PALLET_TOWN`, player `(5, 6)` facing down, settled. The checkpoint stays Pallet `(3, 17)` facing up. `(5, 6)` down is the fly warp in `data/maps/special_warps.asm` `.PalletTown`. `(3, 17)` up is the Hall plan's blackout checkpoint. Lane I's note of the real sequence 512 continue is the same cell: Pallet `(5, 6)` down. No defect note. | `pallet-continue-display.png` (sha256 `5bcf3b3e34fb9741c4fe31258e44f55367c8a8f85dfd0c59802c422f75085452`). The raw shot `pallet-continue.png` is the same bytes. |
| 2. Cerulean Cave guard is gone | **Not run.** Sequence 512 was not loaded, so the Cerulean entrance was not shown. | |
| 3. Enter Cerulean Cave 1F | **Not run.** Same missing save. | |
| 4. Postgame save and reload returns to the saved tile | **Not run.** A reload of the original Hall file takes the Hall continue path again. The check needs a save made after that continue, from sequence 512. | |

No `tools/notes/lane-e-*` note and no new failing test. The continue cell matches the landed pokered spawn in `tools/tests/test_lane_k_hof_continue_pallet.py`.
