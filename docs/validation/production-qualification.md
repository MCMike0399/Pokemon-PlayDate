# Production qualification

| Date | Commit | main.pdz sha256 | door.map.end peak KiB | Smoke |
| --- | --- | --- | --- | --- |
| 2026-12-15 | `746aa47bb15cf9681751c7cab9bb67fcfb22c0cc` on `c83f7484` | `00a2bd062f47bd02f9d937292723769cc3c3090c384c11419e7c814f62eac5ee` | 7871.912 | pass, then skip on an unchanged tree |
| 2026-12-15 | `621f3c2b140d2761aaf0b590c8843c164402498c` | `343b30905b1e144163fa04f63c2e0570544327949db75882ec2fecab3876c4e3` | 7870.704 | `smoke.sh --force` pass |

The `621f3c2b` row is the requalification after `Source/battle/moves.lua` changed in #32. Three `make compile` runs wrote the same `main.pdz` bytes. `bash tools/cloud/smoke.sh --force` compiled again and left that hash unchanged. The door unittest ran once, on `DISPLAY=:99` with openbox, and recorded three `door.map.end` samples: 7081.785, 7086.917, 7870.704 KiB. The test asserts each sample is under 9216 KiB. The peak is the third sample, taken after the walk reached the grass door. The two earlier peaks on the `746aa47b` tree were 7870.662 and 7871.912 KiB, so this peak sits inside that 1.3 KiB spread. The counter is the production trace heap at phase `door.map.end`, inside the 16645684-byte pool. The walk finished. It did not hit the guard.

Recorded 2026-12-15. The bundle below was built from commit `746aa47bb15cf9681751c7cab9bb67fcfb22c0cc`, rebased onto `origin/integration/finish-game` at `c83f748416d6905cfc5ffb5cd47caf1b3ada2898`. SDK `3.1.2` at `~/Developer/PlaydateSDK`. `PokemonPoC.pdx` has no `dev` directory (4962 files). Tooling edits after that commit do not change `Source`.

## Build

`make compile` runs this command when `PLAYDATE_SDK_PATH` is `~/Developer/PlaydateSDK`:

```sh
python3 tools/build.py --sdk /home/ubuntu/Developer/PlaydateSDK --output PokemonPoC.pdx
```

That command and the `make compile` step inside `tools/cloud/smoke.sh` both call `tools/build.py`. Three compiles on this commit kept the same `main.pdz` bytes. `pdc` rewrites `pdxinfo` `buildtime` on each compile, so a tar of the whole `.pdx` changes every build.

## Bundle hashes

`main.pdz` sha256, stable across those three compiles:

```text
00a2bd062f47bd02f9d937292723769cc3c3090c384c11419e7c814f62eac5ee
```

`.pdx` sha256 of the `make compile` output whose `pdxinfo` says `buildtime=850611706`. The command is `tar --sort=name --mtime='@0' --owner=0 --group=0 --numeric-owner -cf - PokemonPoC.pdx | sha256sum`.

```text
5a3e4222a9a8d3a3a8d841718b01d900f322a2fda4bc51680db2ed36b51bfc2c
```

A second compile changes that archive hash because `buildtime` changes. Replacing the `buildtime=` line with `buildtime=0` and hashing the sorted file bytes (mtime 0, uid 0, gid 0) returned the same digest on the builds that were compared:

```text
0e364ba7c10975463333a8fb76739a7247ee65103837e1dab946114e6cabcb51
```

The only file that differed between two back-to-back compiles was `PokemonPoC.pdx/pdxinfo`.

## Production door

`python3 -m unittest tools.tests.test_production_door_budget` on the real Simulator ini.

Before the key lookup, with `ShowElist=0` as line 1 and `MallocPoolSize=16645684` later in the root section:

```text
AssertionError: 'ShowElist=0' != 'MallocPoolSize=16645684'
```

The lookup keeps the last `MallocPoolSize` line in the root section and stops at the first `[` header. After that change, on this rebased tree, with openbox on `DISPLAY=:99` advertising `_NET_ACTIVE_WINDOW`:

```text
Ran 1 test in 84.679s
OK
door.map.end KiB: 7081.733, 7086.865, 7870.662
```

The same test, run again after the parcel prune and skip changes, with openbox still on `:99`:

```text
Ran 1 test in 84.941s
OK
door.map.end KiB: 7082.983, 7088.115, 7871.912
```

The guard in that test is 9216 KiB. The walk copies `Source` without `dev` and fails if the bundle contains `dev`. `git diff c83f7484 HEAD -- Source ':!Source/dev'` is empty, and `main.pdz` matches the hash above. The `make compile` inside the 77.501 second smoke below left that `main.pdz` hash unchanged.

The first attempt, before openbox was up, died in `xdotool windowactivate` with `Your windowmanager claims not to support _NET_ACTIVE_WINDOW`. `xprop` exits 0 when the atom is missing, so the old bootstrap check never started openbox. `display_has_wm` now requires `_NET_ACTIVE_WINDOW`. A later bootstrap with openbox absent started one openbox.

## Smoke concurrency

`python3 -m unittest tools.tests.test_smoke_concurrency`

While `--parcel-dir` deleted `~/Developer/Pokemon-PlayDate-env/parcel-bundle`:

```text
AssertionError: [AssertionError('run a marker missing at /tmp/smoke-parcel-_39ynnxj/Developer/Pokemon-PlayDate-env/parcel-bundle')]
```

After each call creates `parcel-runs/parcel.XXXXXX` and does not remove that shared path, and after eight overlapping `--publish-parcel` calls:

```text
Ran 2 tests in 0.024s
OK
```

After prune and skip coverage (keep the five newest, keep anything newer than one day, keep a held `run.lock`, keep the published target, skip when both hashes match, run when `--force` is set or either hash changes):

```text
Ran 4 tests in 0.134s
OK
```

`tools/harness/run.py` creates `--output` and rejects an existing directory (`output.mkdir(exist_ok=False)`). Smoke therefore passes `parcel-runs/<id>/bundle`, which does not exist yet. A passing smoke publishes a symlink at `~/Developer/Pokemon-PlayDate-env/parcel-bundle` by writing a unique temporary link and renaming it into place. A real directory at that path is left in place.

Smoke drops a `parcel-runs` directory only when it is older than one day, outside the five newest, not the published symlink target, and `flock -n` on its `run.lock` succeeds. The running smoke holds that lock until it exits. Two passing smokes left both bundle directories in place because both were newer than one day. The second symlink pointed at `parcel.MQOb7u/bundle`. `parcel.lWtIyd/bundle/source-manifest.json` from the first run was still present.

## Provisioning

Fresh VM. No SDK and no Simulator ini before the first bootstrap. Commands were `bash tools/cloud/bootstrap.sh` and `bash tools/cloud/smoke.sh` after `. tools/cloud/env.sh`. No prompts. One run each. Load near the end of the smokes was 0.66 on 4 cores. The two passing smokes differ by 0.22 seconds. Bootstrap no-op time is the script's checks. The first bootstrap time is apt plus the 32.2 MB SDK download (log showed about 123 MB/s) and the pokered fetch.

| Run | Seconds | Exit | What the log showed |
| --- | ---: | ---: | --- |
| First `bootstrap.sh` (integration script, before the window-manager check fix) | 20.351 | 0 | `cloud-bootstrap: ok`. Installed packages, SDK, pokered, venv, ini. Did not start openbox. |
| Second `bootstrap.sh` (same script) | 0.362 | 0 | `cloud-bootstrap: ok`. No download. Openbox still absent. |
| `bootstrap.sh` after the check fix, openbox absent | 0.579 | 0 | Started one `openbox --sm-disable`. |
| `bootstrap.sh` again, openbox already running | 0.333 | 0 | `cloud-bootstrap: ok`. Still one openbox. |
| `smoke.sh` before the bundle path fix | 74.779 | 1 | `make compile ok`, then `[Errno 17] File exists` on the `mktemp` directory. Later steps still ran. |
| `smoke.sh` on `746aa47b` | 76.964 | 0 | compile, build-only, harness-smoke, and the Lua subset `ok`. test-harness reported `Ran 57 tests`, `OK (skipped=5)`, each skip `Linux resident guard requires a real /proc pid`. |
| `smoke.sh` again | 77.184 | 0 | Same steps `ok`, including the same 5 skips. Previous parcel directory still present. |
| `smoke.sh` after the skip stamp, unchanged tree | 77.501 | 0 | Full run. Wrote `smoke-last-pass` with the `Source` hash and `main.pdz` hash `00a2bd062f47bd02f9d937292723769cc3c3090c384c11419e7c814f62eac5ee`. |
| `smoke.sh` again, same tree | 0.122 | 0 | `unchanged source and main.pdz, skip`. Did not compile. |

The second bootstrap checks the install and finishes in 0.333 seconds. A second smoke on an unchanged tree skips when `smoke-last-pass` matches the current `Source` hash (every file except `Source/dev`) and the current `PokemonPoC.pdx/main.pdz` hash, and the published `source-manifest.json` is still there. That skip took 0.122 seconds. `bash tools/cloud/smoke.sh --force` runs the five steps anyway. The earlier 77.184 second rerun was before this stamp existed, so it compiled and ran the suites.
