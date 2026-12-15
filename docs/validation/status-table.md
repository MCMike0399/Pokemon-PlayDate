# Status at 1515c35c

Pinned to `1515c35cd4e919bd54b20cb8927b634a24033b69` on `integration/finish-game`.

Each area has one grade. From thinner evidence to stronger evidence, the grades are `implemented`, `host-tested`, `fixture`, `earned`, and `accepted`.

`implemented` means the data or code is in the tree. It does not mean the behavior is finished. `host-tested` means a host test of that behavior passed on this commit. No area has that grade. The pure-host run is not clean, and the coverage rows for these areas are still `source_only`, unbound, or `not_applicable`. `fixture` means a constructed scenario runs. `earned` means real-input play on this commit. `accepted` means independent acceptance.

This commit has no `earned` row and no `accepted` row. `docs/validation/coverage-current.json` has an empty `accepted_milestone_rows` list. No physical Playdate was attached for this table. The device-latency defect in `docs/validation/defect-register.md` stays open, with `boot_accepted` false on the recorded hardware build.

A `native_scoped` or `source_only` label inside the coverage matrix is not a grade in this table. The matrix source fingerprint does not match this tree, so those labels were not re-proven here.

| Area | Grade | What the repo shows on this commit |
| --- | --- | --- |
| world maps | implemented | 248 map slots in the coverage matrix. The world inventory lists 220 playable maps and 2554 entries. 59 entries are bound and 2495 are unbound. |
| trainers and scripts | implemented | The world inventory lists 356 trainers (9 leaders, 324 map trainers, 9 scripted, 14 static). The same inventory binds 59 entries in total. |
| moves | implemented | 430 move rows. Every campaign-path verification is `source_only`. Of reachable moves, 123 are `aligned`, 23 are `partial`, 16 are `unimplemented`, and 1 is `no_showdown`. |
| items | implemented | 132 item rows, all `source_only` on the campaign path. `Source/data/items.lua` has 125 definitions, and 94 set `effect` to `unsupported`. The mechanics inventory marks 21 reachable items `unimplemented` and 4 `partial`. |
| abilities | implemented | 111 ability rows, all `indexed` and `source_only`. Of reachable abilities, 43 are `unimplemented`, 27 are `partial`, and 3 are `no_data_callback`. None are `aligned`. |
| systems | implemented | 28 system rows. Eight are `integrated` with `native_scoped` verification, seven are `sdk_scoped`, eleven are `source_only`, and two are `unreviewed`. Open defects include the Lorelei save, Oak's PC, and unsupported item effects. |
| audio | implemented | 375 audio rows are `not_applicable` and `source_only` on the campaign path. The patch ledger records the audio cue patches as `APPLIED`. This commit has no device audio check. |
| journeys | fixture | `docs/validation/w0-5-journey-limits.md` says Simulator replay covers the title and the intro, and the starter drivers stop at Pallet Town y=6. The defect register's Seafoam, Secret Key, Mewtwo, and rematch routes were recorded on lane branches and were not replayed on this base. |
