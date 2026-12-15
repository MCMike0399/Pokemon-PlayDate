# Parcel startup pin

The four pinned parcel tests error with `authored Pallet/lab startup body changed` when `PARCEL_BUNDLE_SOURCE` is set. The pin is not a stale wrapper hash. The authored Pallet body was removed on purpose. JOURNEY owns the fix.

## What fails

`tools/harness/parcel_journey.py` `load_geometry` calls `canonical_startup_source` on `Source/data/maps.lua`. An assertion there becomes `ProtocolError: authored Pallet/lab startup body changed`. On `621f3c2b` the failing assertion is the wrapper hash in `tools/source_preservation.py`. The recorded wrapper digest is `2d758127b3f138071945ed5b7bc3a7826f9879e619c197e3cc44cd9023df59f5`. The file now hashes to `9f4137417da7377a6b1b73131f1598eac4f724a3be1917d2f686b5b12e9a6d10`. The yield count in that slice is 1, and the pin expects 6. `tools/source_preservation.py`, `tools/harness/parcel_authored.json`, and `Source/data/maps.lua` are the same bytes at `b456876f` and at `621f3c2b`, so this range did not introduce the mismatch.

## First commit that misses the pin

`c59bf215` (`Recognize unchanged Pallet bodies in the journey geometry loader`, 2026-10-29) is the last commit whose own `canonical_startup_source` accepts that commit's `Source/data/maps.lua`. The canonical body hash there is `fcfd2ead05a0`, which is the prefix of `parcel_authored.json` `source_sha256` `fcfd2ead05a05e1d334a3d16862156b25c1334c408d7c90cfd7a8ec89781db16`.

The next edit to `Source/data/maps.lua` is `c00b14ea189c1b6b25d99377c8a656619756caa7` (`Cut Pallet Town over to the imported map and point Fly at it.`, 2026-11-19). That commit deletes the hand-authored Pallet, Red's house, Blue's house, and Oak's Lab tile rows (5 insertions, 276 deletions) and stops registering them. The same check fails at `c00b14ea` and at the three later `maps.lua` commits `3d3ef552`, `6dcf09c3`, and `837a61e6`.

## Recommendation

Do not refresh the wrapper hash. The reviewed collision rows in `tools/harness/parcel_authored.json` still describe the deleted authored town. Updating the wrapper digest would strip a different function and then fail the body hash, or it would bless a body that no longer matches the reviewed collision reference.

JOURNEY should rebuild the authored geometry pin from the imported Pallet collision, or stop requiring the hand-authored startup body once the imported map is the campaign source. This lane does not change the pin or `Source/data/maps.lua`.
