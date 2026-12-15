# Cloud environment

Every agent runs this before anything else:

```sh
bash tools/cloud/bootstrap.sh && . tools/cloud/env.sh
```

`make cloud-bootstrap` runs `tools/cloud/bootstrap.sh`. Source `tools/cloud/env.sh` in the same shell. `make` cannot export those variables to the shell that invoked it.

Reference for the Playdate SDK setup that `tools/cloud/bootstrap.sh` installs on a Grok Build cloud VM.

## Pins

| Item | Value |
| --- | --- |
| SDK URL | `https://download.panic.com/playdate_sdk/Linux/PlaydateSDK-3.1.2.tar.gz` |
| SDK sha256 | `7e3d912611e82f79007afd2a3a9e68a19c8bfc7025b5f761805f21368470d793` |
| SDK version | 3.1.2 (`pdc --version` prints `3.1.2`) |
| Tarball size | 33810967 bytes |
| pokered | `https://github.com/pret/pokered.git` at `af519899719f0754965776faac0e836a3b906e6d` |
| B2W2 cache | `tools/verify_moves/cache/b2w2/2bf639e5572812a67d2b94903fdcb9d095f5aeb2` |
| Malloc pool | `MallocPoolSize=16645684` |
| Python package | Pillow 12.1.0 from `tools/requirements-dev.txt` |

The sha256 is also the `SDK_SHA256` constant in `tools/cloud/bootstrap.sh`. A download that does not match that digest is deleted and the script exits.

## VM this pin was checked on

Measured on 2026-12-14 while installing the tarball above.

| Item | Value |
| --- | --- |
| OS | Ubuntu 24.04.5 LTS |
| Kernel | Linux 6.12.115+ |
| Architecture | x86_64 |
| Python | 3.12.3 |
| Lua | 5.4.6 (`lua5.4` package, also provides `/usr/bin/lua`) |
| Disk | 254G volume, about 246G free before install |

Panic's Inside Playdate Linux page says to extract the tarball, run `setup.sh`, and set `PLAYDATE_SDK_PATH`. This bootstrap does not run `setup.sh`. It copies `Resources/50-playdate.rules` into `/etc/udev/rules.d/` and symlinks `pdc`, `pdutil`, and `PlaydateSimulator` into `/usr/local/bin`. SDK 3.1.2's `bin/PlaydateSimulator` links `libwebkit2gtk-4.1.so.0` and `libjavascriptcoregtk-4.1.so.0`. Ubuntu 24.04 provides those libraries. The apt list is those sonames plus `xvfb`, `xdotool`, `openbox`, `lua5.4`, and `ffmpeg`.

## Paths

| Path | Role |
| --- | --- |
| `~/Developer/PlaydateSDK` | SDK root. `bin/pdc`, `bin/PlaydateSimulator`, `bin/pdutil`. |
| `~/.Playdate/config` | One line, `SDKRoot=~/Developer/PlaydateSDK`. |
| `~/.config/Playdate Simulator/Playdate Simulator.ini` | Root section: `MallocPoolSize=16645684`, `ShowPerfWarning=0`, `ShowElist=0`. |
| `~/Developer/Pokemon-PlayDate-env/pokered` | Pinned pokered checkout. |
| `~/Developer/Pokemon-PlayDate-env/venv` | Virtualenv with Pillow. |
| `~/Developer/Pokemon-PlayDate-env/env.sh` | Symlink to `tools/cloud/env.sh`. |
| `~/Developer/Pokemon-PlayDate-env/parcel-runs/<id>/bundle` | One `run.py --build-only` output per smoke. The run holds `run.lock` until it exits. |
| `~/Developer/Pokemon-PlayDate-env/parcel-bundle` | Symlink to that bundle. Smoke writes a unique temporary link, then renames it into place. A real directory at this path is left alone. |
| `DISPLAY=:99` | Xvfb `1280x800x24` and openbox. |

`ShowPerfWarning=0` is the flag the Simulator writes when its first-run "Heads up!" dialog is dismissed. `ShowElist=0` is the flag it writes when the developer email dialog is dismissed. Both lines are in the root section, above `[LastUsed]`.

`bootstrap.sh` starts openbox on `:99` when `_NET_ACTIVE_WINDOW` is missing. `xprop` exits 0 when an atom is absent, so the check reads `_NET_SUPPORTED` and looks for that atom. Without it, `xdotool windowactivate` cannot raise the Simulator window.

## Commands

From the repository root:

```sh
bash tools/cloud/bootstrap.sh
. tools/cloud/env.sh
bash tools/cloud/smoke.sh
```

`bootstrap.sh` is idempotent. A second run on an already provisioned VM checks the installed state and does not download the SDK again. `env.sh` is POSIX sh and is meant to be sourced. It exports `PLAYDATE_SDK_PATH`, `POKERED_REFERENCE_DIR`, `KANTO_REFERENCE`, `DISPLAY`, `PATH`, and `POKEMON_ENV`. It exports `PARCEL_BUNDLE_SOURCE` when `~/Developer/Pokemon-PlayDate-env/parcel-bundle/source-manifest.json` exists.

`POKEMON_ENV` is `~/Developer/Pokemon-PlayDate-env`. `PinnedSources` then reads `references/pokeapi/b2w2/<revision>/` there, and bootstrap also links that pin into `tools/verify_moves/cache` when the checkout copy is absent. The cache is gitignored. With both pins set, pure-host on `dba66688` reads 1571 pass, 12 fail, 57 error, 7 skip. Without the cache, 9 tests error and that reading becomes 1565 pass, 9 fail, 66 error, 7 skip. Without `PARCEL_BUNDLE_SOURCE`, the 4 pinned parcel tests skip and the reading becomes 1571 pass, 12 fail, 53 error, 11 skip. The error and skip counts are the GATE-C measurement. The 9 coverage tests added since then do not read either pin. `env.sh` prints one line on stderr when either pin is missing. The shard row field `environment` records the same requirement.

`/etc/profile.d/pokemon-playdate.sh` sources that file for login shells. `~/.bashrc` sources it for interactive non-login bash. `env.sh` sets `DISPLAY=:99` even when the image already exported another display. A non-interactive non-login shell does not read those files. `tools/cloud/smoke.sh` sources `env.sh` itself. Other commands in that kind of shell need `. tools/cloud/env.sh` first.

## How a new agent gets this

`.cursor/environment.json` sets both `install` and `start` to:

```sh
[ ! -d '/agent/repos/Pokemon-PlayDate' ] || cd '/agent/repos/Pokemon-PlayDate' || exit $?
bash tools/cloud/bootstrap.sh
```

`install` runs on an environment build, after checkout, and the resulting disk is the snapshot new agents boot from. `start` runs on every boot because Xvfb does not survive the snapshot. The second run is the fast path.

This repository's current cloud environment is database-managed. `environmentJson` is `{}` and `environmentJsonPath` is unset, so the saved config does not read `.cursor/environment.json` from the repository. Landing this file on the default branch does not fill that config. A person saves the install and start commands (dashboard or `propose-environment-json`) and activates a build of the default branch. A build of any other ref can test the script, and that build cannot be activated. Until then, an agent on a branch that contains these scripts runs `bash tools/cloud/bootstrap.sh` once.

## Smoke

On 2026-12-14, `bash tools/cloud/smoke.sh` passed twice on this already provisioned VM. The first run took 73 seconds. The second took 72 seconds. Those runs treated a provenance `ValueError` as success. That waiver is gone. `make compile` must exit 0. `tools/harness/run.py --build-only` passed. `make test-harness` passed (57 tests, 5 skipped). `make harness-smoke` passed. Evidence is `tools/shots/runs/90671f1e7a2149daa226c0248de9fa06` and `tools/shots/runs/94c29711373549308af372cedd4a8eeb`. The Lua host subset passed (117 tests). A `bash tools/cloud/bootstrap.sh` between those runs printed `cloud-bootstrap: ok` in under 1 second.

`make harness-smoke` used to fail at tick 1 with `stack expected overworld>dialog got title`. The scenario expects the bedroom opening, dialog over the overworld in `reds_house_2f`. The title screen replaced that boot, so tick 1 was the copyright intro. The scenario's first command is now `fixture` with `seed` 0, which is `HarnessFixtures.reset` into that opening. Other scenarios stay on the title. The bedroom stair is at (9, 1). From the spawn (5, 3), `move right 4` then `move up 1` stops on (9, 2). The scenario walks `move up 2`.

Some boots also died in `dev/catalog.lua` with `not enough memory` while registering the midgame exporter. `MidgameCatalogExporter.inventory` had already returned 2250 images at about 13821 KiB. `rows` then built one string-keyed table of every path. That hash resize still failed after a collection freed the `pathOK` match strings (about 819 KiB). `rows` now stores those paths in the 16 path buckets `expectedInventory` already uses. A leftover PlaydateSimulator did not cause it. One boot with an extra simulator still reached the title assert, and later boots with no extra simulator still ran out of memory in `rows`. `smoke.sh` and `bootstrap.sh` do not kill simulators. `smoke.sh` holds a flock on `run.lock` in the parcel directory it is using.

`tools/cloud/smoke.sh` runs:

1. `make compile`. The command must exit 0. `pdc` must exist at `$PLAYDATE_SDK_PATH/bin/pdc`.
2. `python3 tools/harness/run.py --build-only` into `parcel-runs/<id>/bundle`.
3. `make test-harness`.
4. `make harness-smoke` on `DISPLAY=:99`.
5. 58 Lua host modules that pass when `lua5.4` and the pinned pokered tree are present.

Before those steps, smoke drops parcel directories that are older than one day and outside the five newest runs. It does not remove a directory whose `run.lock` is held, or the directory the `parcel-bundle` symlink names. Anything newer than one day stays.

When `~/Developer/Pokemon-PlayDate-env/smoke-last-pass` records the current `Source` hash (every file except `Source/dev`) and the current `PokemonPoC.pdx/main.pdz` hash, and the published `source-manifest.json` is still present, smoke prints `unchanged source and main.pdz, skip` and exits 0. `bash tools/cloud/smoke.sh --force` runs the five steps anyway. A passing full run rewrites the stamp. A change under `tools/` does not by itself change the `Source` hash. Use `--force` after a smoke-script or host-test edit.

These 12 Lua modules still fail on `b456876f` after bootstrap. They are not in the smoke list. Later lanes own them.

| Module | Failure |
| --- | --- |
| `test_endgame_story` | `import` is nil in `endgameStory.lua` |
| `test_lane_d_endgame` | same `import` stub |
| `test_lane_e_credits_fidelity` | same `import` stub |
| `test_lane_e_hall_of_fame_draw` | same `import` stub |
| `test_lane_e_hall_of_fame_fidelity` | same `import` stub |
| `test_lane_e_postgame_continue` | same `import` stub |
| `test_lane_h_cerulean_cave` | `questFlag` is nil in `postgameStory.lua` |
| `test_lane_e_learn_forget_boxes` | missing `/tmp/pokered/engine/pokemon/learn_move.asm` |
| `test_lane_e_learn_forget_sequence` | missing `/tmp/pokered/home/text.asm` |
| `test_lane_e_the_end_hold` | missing `/tmp/pokered/scripts/HallOfFame.asm` |
| `test_lane_g_front_end` | missing `engine/movie/title.asm` from the path that test reads |
| `test_lane_e_counter_multihit` | `No module named 'gap_move_cases'` |

W0-4a owns the hard-coded `/tmp/pokered` paths. W0-4b owns the Playdate `import` stub.
