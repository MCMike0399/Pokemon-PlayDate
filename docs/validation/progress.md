# Execution ledger

Integration commit `1515c35c` (`1515c35cd4e919bd54b20cb8927b634a24033b69`) on `integration/finish-game`. No campaign milestone is accepted on this commit. `accepted_milestone_rows` in `docs/validation/coverage-current.json` is empty. No physical Playdate was attached. The November diary is [progress-history-2026-11.md](progress-history-2026-11.md). Grades are in [status-table.md](status-table.md).

## Current commit

The campaign code is in the tree. Journey evidence on this commit is narrower than that code. `docs/validation/w0-5-journey-limits.md` says Simulator replay covers the title and the intro, and the starter drivers stop at Pallet Town y=6. A player can boot the intro from that evidence. A played path through Brock, the League, or a device session is not established here.

## Current milestone

Wave 0 is the current milestone. Every lane below is an ancestor of `1515c35c`. The wave is merged as tooling. Player-milestone acceptance is still open.

1. W0-0, pull request 15, `bbc9ebe0`. Cloud bootstrap, SDK 3.1.2, and `tools/cloud/smoke.sh`.
2. W0-1, pull request 24, `1515c35c`. Class runner, baseline `b456876f`, and `gate_compare.py`. This merge is the tip.
3. W0-2, pull request 14, `e62f138a`. Patch ledger and the defect register.
4. W0-3a, pull request 16, `1fc1a85f`. Pokered world inventory.
5. W0-3b, pull request 17, `806e67ec`. Mechanics exposure against Gen V.
6. W0-3c, pull request 19, `392a4fd4`. `--release` coverage punch list.
7. W0-4a, pull request 21, `f5ce3dfd`. Host tests read the cloud env contract.
8. W0-4b, pull request 18, `e4f2994f`. Historical host-test repair.
9. W0-4c, pull request 20, `f41ab8f3`. Cut classification and production provenance.
10. W0-5, pull request 22, `f20e54ee`. Deterministic journey legs, with the limits above.
11. W0-6, pull request 23, `9709e7cc`. Name Rater lookups past the map edge are skipped.

W0-1 merged after W0-4a. `docs/validation/compare-f5ce3dfd.md` compares the baseline with `f5ce3dfd`. The comparison target is that commit.

## Open defects

`docs/validation/defect-register.md` lists 13 open defects. None are marked accepted. The rows are route8-shift-cancel, name-rater-rename, credits-hishida, hall-slide, lorelei-1337, cerulean-door-inflate, oak-pc, guard-spec-dire-hit, item-effects-unsupported, kanto-provenance, device-latency-2026-11-08, catalog-memory-247d60a9, and mewtwo-catch-diagnostic.

The register still says kanto-provenance fails on base `b456876f`. `make compile` on this commit exits 0. That build calls `generate_declarations`. The punch list still copies the register row, so the generated list and the compiler disagree.

device-latency-2026-11-08 records `boot_accepted` false. This lane did not flash a device.

The committed patch ledger has 146 notes. 135 are `APPLIED`, 6 are `SUPERSEDED`, 0 are `PENDING`, and 5 are `OBSOLETE`.

## Work in flight

No feature lane is open on this tip. Wave 1 is next, in the plan's merge order. M1-SAVE-A, then M1-BATRULE, then M1-MOVE-DATA, M1-ITEM, and M1-HELD. Then M1-MOVE-BEHAVIOR, M1-ABILITY, and M1-BATUI. Then M1-PARTY-A, M1-BAG, M1-PC-DEX, and M1-FRONT. Then M1-LEAGUE, M1-HALL, M1-AUD-DATA, M1-AUD-CUES, M1-RESIDENCY, and M1-HARNESS. M1-SAVE-B stays independent of that chain.

The coverage fingerprint is stale. W0-3c owns `docs/validation/coverage-current.json`. This lane does not regenerate it. The next lane that owns those outputs has to refresh the snapshot before anyone treats the committed punch list as current.

## Decisions and measurements

Commands were run once on this commit after `bash tools/cloud/bootstrap.sh` and `. tools/cloud/env.sh`. The machine had 4 cores. Load average at the start of the host run was 0.23. The figures below are outcome counts from that single run.

`python3 tools/check_coverage_matrix.py --project . --matrix docs/validation/coverage-current.json --release` exits 1. Findings: 3236.

| Check | Findings |
| --- | ---: |
| missing_inventory | 2356 |
| unresolved_dependency | 0 |
| reachable_unimplemented | 266 |
| unexplained_exclusion | 4 |
| missing_acceptance | 595 |
| stale_acceptance | 1 |
| structural_assert | 1 |
| unassigned_deficiency | 0 |
| open_defect | 13 |

The largest lanes are M2-A 1529, M2-B 314, M1-PC-DEX 306, M2-F2 195, M2-C2 127, M1-ABILITY 118, M1-HELD 112, M2-C1 100, M2-D1 98, and M1-MOVE-BEHAVIOR 81.

Pull request 19, and the committed `coverage-current.md`, say 3234 findings, with `stale_acceptance` 0 and `structural_assert` 0. The fresh run is higher by two fingerprint rows. The other lane totals match that committed list. The two new rows are `stale_acceptance` `snapshot` and `structural_assert` `validate`, both `matrix stale: Source fingerprint differs`.

`test_complete_source_indices_without_completion_promotion` fails on that sentence. `validate()` with the current-source check disabled returns ok, with 1513 rows, 248 map slots, 430 moves, 132 items, and 375 audio sources. Pinned evidence-file hashes still match. This test has no second structural failure. The fingerprint moved because three Source files differ from `b456876f`, the commit that stored `3eef56a2f2d52749031c7f7b1a0030064cf3703a6bfddaccbe2aa80fec3df32f`. Those files are `Source/battle/moveSupport.lua` (Cut classification), `Source/game/story.lua` (Name Rater bounds), and `Source/dev/catalog.lua` (exporter path buckets). The live fingerprint is `bb0f8a4a97f2a8b6e7ba8adef6049a3cb79289cd7d34c88ff82e2928c864c287`.

`python3 tools/run_tests.py --class pure-host --project .` selected 1623 tests. 1532 passed, 17 failed, 62 errored, and 12 skipped. Exit 1. 1532 + 17 + 62 + 12 = 1623. The fingerprint test is one of the 17 failures. The other 16 are stale pins, projection mismatches, or patches that do not apply. Of the 62 errors, 19 miss the abilities oracle, 15 miss field-move pins, 9 miss `gap_move_cases`, 7 report a changed Pallet startup body, 6 miss the Saffron guards manifest, 4 miss NPC-trade reference files, 1 misses a proof region, and 1 is `test_move_failure_phazing` with no single exception line.

`docs/validation/compare-f5ce3dfd.json` records pure-host 1527 pass, 14 fail, 74 error, and 8 skip on `f5ce3dfd`. That file has 131 diffs against baseline `b456876f` (66 outcome, 61 timeout, 3 unexpected, 1 skip). The only pass-to-fail in that file is the fingerprint test. Pull request 21 said no previously passing test went red on a different runner (1593 ran, 18 fail, 28 error, 12 skip). Those two statements use different collections. The compare file says so.

`make compile` exits 0. `bash tools/cloud/smoke.sh` exits 0. It reports compile ok, build-only ok, `make test-harness` ok (57 tests, 5 skipped), harness-smoke ok, and the Lua host subset ok (117 tests). This run did not repeat the sdk-compile, simulator, or device classes. On `f5ce3dfd`, the contract suites that were not already a pass on the baseline finished 53 pass, 12 fail, and 2 timeout. Smoke does not run those suites. A green smoke result does not clear them.

The untouched baseline in `docs/validation/baseline-b456876f.md` was not re-run. Its pure-host method row is 1620 tests, 1470 pass, 42 fail, 101 error, and 7 skip, with `make compile` failing on a provenance pin and harness-smoke timing out. `docs/validation/host-tests-triage.md` counted a discover on base `b456876f` (1596 tests, 43 failures, 86 errors). That command is separate from this class runner.
