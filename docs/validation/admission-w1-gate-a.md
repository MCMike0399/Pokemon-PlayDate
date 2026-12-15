# W1-GATE-A admission

Revision under test `67c8f0a9e29710999e73213103b99eb22efd8969`. Baseline `b456876fe9072c62ffa2ff7d71d03d6419543067`. Each named contract ran in its own Simulator with the shard limits 120/90/1800. `MallocPoolSize` stayed `16645684`. Display was `:99` with openbox.

The published rows, including failure tails, are `admission-contracts-b456876f.json`, `admission-contracts-67c8f0a9.json`, and `admission-contracts-diff.json`. Catalog rows are `admission-catalogs-67c8f0a9.json`.

## Host pins

With the gitignored verify_moves cache and `PARCEL_BUNDLE_SOURCE` both set, pure-host on integration `dba66688` reads 1571 pass, 12 fail, 57 error, 7 skip. GATE-C measured the two gaps on the previous 1638-test suite. The 9 coverage tests added in GATE-B do not read either pin, so the pass counts below include them and the error and skip counts stay as measured.

A missing cache moves 9 tests to error. The reading becomes 1565 pass, 9 fail, 66 error, 7 skip.

An unset `PARCEL_BUNDLE_SOURCE` makes the 4 pinned parcel tests skip. The reading becomes 1571 pass, 12 fail, 53 error, 11 skip.

`tools/cloud/bootstrap.sh` installs the cache at `$POKEMON_ENV/references/pokeapi/b2w2/<revision>` and links it into `tools/verify_moves/cache` when that checkout path is absent. It also publishes the parcel bundle. `tools/cloud/env.sh` exports `POKEMON_ENV` and `PARCEL_BUNDLE_SOURCE`, and prints one line when either pin is missing. Every shard row carries the same check in `environment`.

## SAVE-A contracts

Isolated shards on `67c8f0a9` match the SAVE-A counts.

| Suite | Isolated result | Score |
| --- | --- | --- |
| scripted-npc | pass, 20.7s | 26 passed, 0 failed |
| specimen-sex-light-ball | pass, 18.3s | 40 passed, 0 failed |
| pc-ui | pass, 21.9s | 37 passed, 0 failed |

The same three commands in one process fail. `scripted-npc` still scores 26/0, then `contracts.lua:89` reports `unknown contract suite: specimen-sex-light-ball` because `releaseUnselected` nils every other suite. That is the grouping condition.

`catalog pewter` and then `contracts scripted-npc` in one process fail in `pewterCatalogExporter.lua:82` with `copyImage failed: out of memory`. The contract does not start. A new process after that exporter exits runs `pc-ui` and passes in 22.1s. The pool does not stay dirty across processes.

On `b456876f`, isolated `specimen-sex-light-ball` and `pc-ui` also pass at 40/0 and 37/0. Isolated `scripted-npc` never becomes ready. The simulator log is `BOOTERROR dev/catalog.lua:177: not enough memory`, and the command log is only `ready handshake timed out`.

## Other contracts

`field-world` fails 1 of 34 on both revisions. The test is `Save Continue resets Cut under tree with old position and unrelated delta`. The line is `sourceMaps.lua:428`, `unknown canonical source tile: base:2`. Score 33 passed, 1 failed. Owner RESIDENCY and SAVE-A. This is the same failure SAVE-A reported.

`grass-cut` on `67c8f0a9` fails 1 of 35 at `grassCutContracts.lua:560` with the same `base:2` tile. Score 34 passed, 1 failed. On `b456876f` the boot dies at `catalog.lua:177` before the suite runs. Owner RESIDENCY and M2-A0.

`kanto-scenes` passes on `b456876f` at 27/0. On `67c8f0a9` it fails 6 of 27, each at `ceruleanSceneContracts.lua:75` with `not enough memory`. Owner M2-A0 and HARNESS, with the heap on RESIDENCY.

`cerulean-story` does not become ready on `b456876f` (`catalog.lua:177`). On `67c8f0a9` it fails 4 of 31 at the same `ceruleanSceneContracts.lua:75` allocation. Owner M2-A2 and HARNESS.

`cerulean-ambient-dialogue` does not become ready on `b456876f`. On `67c8f0a9` the suite reaches its tests and 27 of them index a nil `CeruleanSceneContracts` at `ceruleanAmbientDialogueContracts.lua:32`. The named shard releases that suite before these tests run. Owner HARNESS.

`source-map-activation` passes on `67c8f0a9` at 29/0. The baseline boot times out at `catalog.lua:177`. The pass-to-fail from the earlier gate report is not reproduced by one named shard.

`pewterInstallContracts` passes on `67c8f0a9` at 21/0. The baseline boot times out the same way.

`vermilion-ship` passes on both revisions at 31/0.

`cerulean-catalog` and `comprehensive-catalog` fail on `67c8f0a9` with `not enough memory` while checking the protected inventory. Owner HARNESS.

## Catalog export

All four exporters fail before `catalog.json` exists, so the protected comparison has no complete candidate. The baseline under `docs/validation/catalog-pewter` was not regenerated.

| Exporter | Seconds | Cause | Frames written |
| --- | --- | --- | --- |
| pewter | 19.9 | `pewterCatalogExporter.lua:82` copyImage out of memory | 220 |
| cerulean | 19.4 | `catalog.lua:242` not enough memory | 314 |
| vermilion | 20.8 | `catalog.lua:242` not enough memory | 386 |
| midgame | 64.4 | `catalog.lua:242` not enough memory | 2050 |

## Other assignments

The production door test passed in 84.6s. The three samples were 7081.738, 7086.870, and 7870.657 KiB, under the 9216 KiB guard.

With `PARCEL_BUNDLE_SOURCE` set, the four pinned parcel tests run and error on `authored Pallet/lab startup body changed`. They no longer skip. That startup hash is unchanged by this lane.

With the move cache present, the runtime-coverage tests fail because Protect, Solar Beam, Skull Bash, and Bide evidence is stale. `test_runtime_sdk_evidence` reports the same stale Protect projection. Owner MOVE-BEHAVIOR and BATRULE. The coverage hashes were not refreshed. A missing cache turns that class into setup errors instead, which is the 9-test shift above.

The retrigger heap failure stays with RESIDENCY. This session did not re-run that simulator test.

## Pure-host on this branch

`python3 tools/run_tests.py --class pure-host` on `269b46be`, after rebase onto `49c2227c`, selected 1638 tests. Both pins were set. The counts are 1562 pass, 12 fail, 57 error, 7 skip. That is the qualified reading. `make compile` exited 0.

The 12 failures are the stone-tag hash, three lane-e patches against `battle.lua` and `gbFont.lua`, the three stale runtime-coverage assertions, the stale Protect projection, `Source/data/maps.lua`, and two substitute-art freezes. None of those files are in this change.

`bash tools/cloud/smoke.sh --force` then passed. `make test-harness` ran 57 tests with 5 skipped. `make harness-smoke` passed. The Lua host subset ran 117 tests and passed.

## Pure-host after GATE-B

Rebased onto `dba66688`. `python3 tools/run_tests.py --class pure-host` selected 1647 tests with both pins set. Counts are 1571 pass, 12 fail, 57 error, 7 skip. All 1638 ids shared with the `49c2227c` run kept the same outcome. The 9 new ids all passed. They are the coverage-matrix schema test, seven coverage-release tests, and `test_vicegrip_matches_the_showdown_id`.

`bash tools/cloud/bootstrap.sh` on this tree printed `cloud-bootstrap: ok` and republished the parcel bundle after the Source stamp changed. Sourcing `env.sh` with an empty `HOME` and no inherited `PARCEL_BUNDLE_SOURCE` leaves that variable unset and prints both missing-pin lines. Sourcing it on this machine exports the parcel manifest.
