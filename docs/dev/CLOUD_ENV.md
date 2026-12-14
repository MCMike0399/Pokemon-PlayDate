# Cloud environment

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

Panic's Inside Playdate Linux steps are extract the tarball, run `setup.sh`, and set `PLAYDATE_SDK_PATH`. SDK 3.1.2's `bin/PlaydateSimulator` links `libwebkit2gtk-4.1.so.0` and `libjavascriptcoregtk-4.1.so.0`. Ubuntu 24.04 provides those libraries. The bootstrap package list is the apt names for those sonames plus `xvfb`, `xdotool`, `openbox`, `lua5.4`, `ffmpeg`, and the `setup.sh` helpers.

## Paths

| Path | Role |
| --- | --- |
| `~/Developer/PlaydateSDK` | SDK root. `bin/pdc`, `bin/PlaydateSimulator`, `bin/pdutil`. |
| `~/.Playdate/config` | One line, `SDKRoot=~/Developer/PlaydateSDK`. |
| `~/.config/Playdate Simulator/Playdate Simulator.ini` | `MallocPoolSize=16645684` and `ShowPerfWarning=0`. |
| `~/Developer/Pokemon-PlayDate-env/pokered` | Pinned pokered checkout. |
| `~/Developer/Pokemon-PlayDate-env/venv` | Virtualenv with Pillow. |
| `~/Developer/Pokemon-PlayDate-env/env.sh` | Symlink to `tools/cloud/env.sh`. |
| `~/Developer/Pokemon-PlayDate-env/parcel-bundle` | Created by smoke's `run.py --build-only`. |
| `DISPLAY=:99` | Xvfb `1280x800x24` and openbox. |

`ShowPerfWarning=0` is the flag the Simulator writes when its first-run "Heads up!" dialog is dismissed. The bootstrap writes that line so the dialog does not block a later `make harness-smoke`.

## Commands

From the repository root:

```sh
bash tools/cloud/bootstrap.sh
. tools/cloud/env.sh
bash tools/cloud/smoke.sh
```

`bootstrap.sh` is idempotent. A second run on an already provisioned VM checks the installed state and does not download the SDK again. `env.sh` is meant to be sourced. It exports `PLAYDATE_SDK_PATH`, `POKERED_REFERENCE_DIR`, `KANTO_REFERENCE`, `DISPLAY`, and `PATH`. It exports `PARCEL_BUNDLE_SOURCE` only when `~/Developer/Pokemon-PlayDate-env/parcel-bundle` exists.

`/etc/profile.d/pokemon-playdate.sh` sources `~/Developer/Pokemon-PlayDate-env/env.sh` for login shells. `env.sh` sets `DISPLAY=:99` even when the image already exported another display.

## How a new agent gets this

`.cursor/environment.json` sets both `install` and `start` to:

```sh
[ ! -d '/agent/repos/Pokemon-PlayDate' ] || cd '/agent/repos/Pokemon-PlayDate' || exit $?
bash tools/cloud/bootstrap.sh
```

`install` runs on an environment build, after checkout, and the resulting disk is the snapshot new agents boot from. `start` runs on every boot because Xvfb does not survive the snapshot. The second run is the fast path.

This repository's current cloud environment is database-managed. `environmentJson` is `{}` and `environmentJsonPath` is unset. The saved config stays empty until a build of the default branch is activated. A build of a non-default branch can test the install command, and that build cannot be activated. Until activation, an agent on a branch that contains these scripts runs `bash tools/cloud/bootstrap.sh` once.

## Smoke

On 2026-12-14, `make harness-smoke` launched PlaydateSimulator 3.1.2 on `DISPLAY=:99` with `MallocPoolSize=16645684` already in the ini. The game stopped during startup at `dev/catalog.lua:177` with `not enough memory`, inside `MidgameCatalogExporter.register`. The Lua heap was about 12880 KiB. That is the harness catalog allocation on this commit. `make compile` stopped on `ValueError: transform dependency changed: world/sourceMaps.lua`. `tools/harness/run.py --build-only` and `make test-harness` passed (57 tests, 5 skipped).

`tools/cloud/smoke.sh` runs:

1. `make compile`. A provenance `ValueError` (`transform dependency changed`, `SDK export changed`, `content pins changed`, or `provenance`) is accepted until lane W0-4c. `pdc` must exist at `$PLAYDATE_SDK_PATH/bin/pdc`.
2. `python3 tools/harness/run.py --build-only`.
3. `make test-harness`.
4. `make harness-smoke` on `DISPLAY=:99`.
5. 58 Lua host modules that pass when `lua5.4` and the pinned pokered tree are present.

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
