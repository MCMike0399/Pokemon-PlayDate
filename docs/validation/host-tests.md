# Reproducing the complete host checks

Run from the repository root with Python3, Git and Playdate SDK3.1.2 installed
at `~/Developer/PlaydateSDK` (or set `PLAYDATE_SDK_PATH`). This creates a private
reference checkout, virtual environment and compile-only bundle. It does not
launch Simulator or access an existing game's saves.

```sh
(
set -eu
validation_root=$(mktemp -d /private/tmp/pokemon-host.XXXXXX)
python3 -m venv "$validation_root/venv"
validation_python="$validation_root/venv/bin/python"
"$validation_python" -m pip install -r tools/requirements-dev.txt
git clone --no-checkout https://github.com/pret/pokered.git "$validation_root/pokered"
git -C "$validation_root/pokered" checkout --detach af519899719f0754965776faac0e836a3b906e6d
test "$(git -C "$validation_root/pokered" rev-parse HEAD)" = af519899719f0754965776faac0e836a3b906e6d
"$validation_python" - <<'PY'
from tools.verify_moves.fetch_pokeapi import PinnedSources
sources = PinnedSources(fetch=True)
sources.all()
print('Verified pinned B2W2 reference cache:', sources.cache)
PY
"$validation_python" tools/harness/run.py --build-only --output "$validation_root/bundle" snapshot
POKERED_REFERENCE_DIR="$validation_root/pokered" \
KANTO_REFERENCE="$validation_root/pokered" \
PARCEL_BUNDLE_SOURCE="$validation_root/bundle" \
"$validation_python" - <<'PY'
import unittest
suite = unittest.defaultTestLoader.discover('tools/tests')
result = unittest.TextTestRunner(verbosity=2).run(suite)
if result.skipped:
    raise SystemExit('Unaccepted skipped checks: ' + repr(result.skipped))
raise SystemExit(not result.wasSuccessful())
PY
)
```

Stop if any setup command fails. Existing verified reference trees and a fresh
compile-only bundle can also supply those three environment variables. Tests
independently validate pinned reference bytes; the current generator output is
not a replacement oracle. The separate B2W2 cache is populated and checked before
tests; missing inputs fail rather than silently skipping runtime-report checks.
`PARCEL_BUNDLE_SOURCE` supplies the compiled staging
tree and its source manifest for host geometry checks. Compile-only staging and
host success establish neither gameplay nor visual/Simulator acceptance.

For real SDK sessions, follow [the harness contract](harness.md). Only the
designated runtime owner may launch them; use fresh evidence paths and retain
the exact Source fingerprint. The current executed outcomes and remaining
defects belong in [the progress ledger](progress.md), not this command recipe.

The P0 host fixtures based on `309194ee` retain the original Vermilion proposal
inventory: the manifest, compact cache and tile grids. Runtime map JSON belongs
to the active cache generator, not that historical preparation inventory.
Restart mailbox doubles replace only the restart module's process API and stub
its runtime preflight; they never replace the shared Python subprocess API or
probe the physical device. Learnset exposure checks use the shared Python data
parser, which accepts compact and expanded records without executing Lua.

The frozen import fixture remains unchanged. The production artifact check
retains its complete ordered inventory and registrations, permits only the
reviewed `game/bootTrace` and `game/bootstrap` additions, and reads indented
imports and registrations. Renderer preservation compares the original helpers
and complete tile definitions byte for byte; only the exact reviewed image-table
cache section is pinned separately. Original tile constructor assignments remain
protected as well.

After root finishes changing Source, regenerate the two journey projections
from the integrated checkout, review their diff, and check them again:

```sh
source ~/Developer/Pokemon-PlayDate-env/env.sh
python3 tools/generate_cerulean_journey.py --source Source
python3 tools/generate_vermilion_journey.py --source Source
python3 tools/generate_cerulean_journey.py --source Source --check
python3 tools/generate_vermilion_journey.py --source Source --check
```

The strict preparation verifier still rejects stale provenance. Changing the
preparation generator or its shared cache generator changes their recorded
hashes even when every generated content artifact is identical. Generate fresh
candidates outside Source and compare them before root decides how to record
the new provenance; do not modify accepted evidence to make a check pass:

```sh
regeneration_root=$(mktemp -d "$HOME/Developer/Pokemon-PlayDate-env/evidence/p0-host-regeneration.XXXXXX")
python3 tools/generate_vermilion_preparation.py --reference "$POKERED_REFERENCE_DIR" --output "$regeneration_root/vermilion-preparation"
python3 tools/generate_vermilion_preparation.py --reference "$POKERED_REFERENCE_DIR" --output "$regeneration_root/vermilion-preparation" --check
python3 tools/generate_source_map_cache.py --manifest Source/data/sourceMaps.json --source-root Source --output "$regeneration_root/source-map-cache"
python3 tools/generate_source_map_cache.py --manifest Source/data/sourceMaps.json --source-root Source --output "$regeneration_root/source-map-cache" --check
diff -ru Source/data/vermilionPreparation "$regeneration_root/vermilion-preparation"
diff -ru Source/data/sourceMapCache "$regeneration_root/source-map-cache"
```

A `diff` exit status of 1 means differences require review. The preparation
comparison at this base differs only in the generator hashes in `provenance.json`.
The strict installed-output checks intentionally remain red until root resolves
that provenance. Their missing, mutated and extra artifact rejection stays intact.

`tools/references/move-producer-migrations.json` freezes `legacy_rows_sha256`
at `ad40fd9b5592a4ffeb88dcfc9243cc56034b2f4ea5b2da6bb3f2a8c129da45ea`.
`tools/references/early-combat.json` stores the same digest as
`candidate_rows_sha256`. Leave both values in place.

Commit `996f09443538d88204b9baf339a64b9878129947` added three effect payloads
while `Source/battle/moves.lua` was already stamped producer epoch 19.
`mist` gained `SideConditionEffect("mist")`. `mimic` gained `MimicEffect()`.
`minimize` gained `MinimizeEffect()` beside the existing evasion change.
Cut is absent from the digest. `added_moves.cut` removes it before the hash.
Commit `5ae176577e012cde5d319dbb257327f124125796` added Cut.
Without a transition, `legacy_rows` kept the new effect text and hashed to
`0e662bef72e9bb87587bb17bb64d02907006178020d8a46f04209c5ce16a8451`.
That digest is already present at `996f0944`, and it is the same at `5ae17657`.

`mist`, `mimic`, and `minimize` now have version 19 transitions in the migration
contract. Each `after` is the current payload. Each `legacy_suffix` is the row
tail from `89905295`, the `moves.lua` parent of `996f0944`. `legacy_rows` at
epoch 19 rewrites those three payloads, so the inverse digest is the frozen
pin. The rows in `Source/battle/moves.lua` are unchanged. `build_effects` does
not emit these three effects, and `compatible` at epoch 19 does not take a
version 19 edge, so `generate_moves` still refuses to replace the live rows.

The Kanto first-entry export fails when the harness overlay imports `dev/catalog`.
`VisualCatalog.registerExporter` exhausts the Playdate memory pool during
`initialize`, so `GameBootstrap.afterReady` never writes the packet.
`tools/integration/kanto-first-entry/export.py` passes `journey=True` to that
overlay, which skips the catalog import. Defect catalog-memory-247d60a9, owner M1-HARNESS.

Recompute the inverse digest with:

```sh
python3 -B - <<'PY'
import json
from pathlib import Path
from tools import move_producer_contract as contract
text = Path("Source/battle/moves.lua").read_text()
rows = contract.legacy_rows(contract.read_rows(text), contract.producer_epoch(text))
print(contract.digest(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()))
PY
```

Coverage freshness is independent of these fixtures. There is no checked-in
coverage-matrix generator. Root must review the matrix's rows, source snapshot
and evidence references after integration, preserving historical evidence
identities; changing only its fingerprint would relabel stale evidence. Validate
that reviewed result with:

```sh
python3 tools/check_coverage_matrix.py --project "$PWD" --matrix docs/validation/coverage-current.json
```

Then rebuild the compile-only bundle used by `PARCEL_BUNDLE_SOURCE` and rerun the
complete host recipe above. These commands provide no Simulator or hardware
acceptance.
