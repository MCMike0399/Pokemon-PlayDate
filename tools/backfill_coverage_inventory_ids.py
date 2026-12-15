#!/usr/bin/env python3
"""Write inventory_ids onto map slots from the world inventory and installed source maps.

The list is derived. A second run leaves the matrix bytes unchanged. Facets,
evidence, and acceptance lists are not rewritten.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.coverage_inventory_ids import ids_for_map, installed_map_ids

MATRIX = "docs/validation/coverage-current.json"
WORLD = "docs/validation/inventory-world.json"
SOURCE_MAPS = "Source/data/sourceMaps.json"
ROW_PATTERN = re.compile(
    r'(      "id": "(map:[^"]+)",\n)'
    r'(?:      "inventory_ids": \[\],\n|      "inventory_ids": \[\n(?:.|\n)*?      \],\n)?'
    r'(      "kind": "map_slot",\n)'
)


def render_inventory_ids(ids):
    if not ids:
        return '      "inventory_ids": [],\n'
    lines = ['      "inventory_ids": [']
    last = len(ids) - 1
    for index, ident in enumerate(ids):
        comma = "," if index != last else ""
        lines.append(f'        "{ident}"{comma}')
    lines.append("      ],")
    return "\n".join(lines) + "\n"


def assignments(matrix, world, source_maps):
    installed = installed_map_ids(source_maps)
    entries = world["entries"]
    found = {}
    for row in matrix["rows"]:
        if row["kind"] != "map_slot":
            continue
        found[row["id"]] = ids_for_map(row["source"]["constant"], entries, installed)
    return found


def apply_assignments(text, updates):
    def replace(match):
        row_id = match.group(2)
        if row_id not in updates:
            raise SystemExit("map row has no derived inventory ids: " + row_id)
        return match.group(1) + render_inventory_ids(updates[row_id]) + match.group(3)

    rewritten, count = ROW_PATTERN.subn(replace, text)
    if count != len(updates):
        raise SystemExit(f"patched {count} map rows, expected {len(updates)}")
    return rewritten


def same_acceptance(before, after):
    if before["snapshot"] != after["snapshot"]:
        return False
    if before.get("accepted_milestone_rows") != after.get("accepted_milestone_rows"):
        return False
    facets = ("campaign_path", "regional_fidelity", "full_mechanics")
    old = {row["id"]: row for row in before["rows"]}
    new = {row["id"]: row for row in after["rows"]}
    if set(old) != set(new):
        return False
    for ident, row in old.items():
        for facet in facets:
            if row[facet] != new[ident][facet]:
                return False
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    project = args.project.resolve()
    matrix_path = project / MATRIX
    text = matrix_path.read_text()
    matrix = json.loads(text)
    world = json.loads((project / WORLD).read_text())
    source_maps = json.loads((project / SOURCE_MAPS).read_text())
    rewritten = apply_assignments(text, assignments(matrix, world, source_maps))
    after = json.loads(rewritten)
    if not same_acceptance(matrix, after):
        raise SystemExit("inventory id backfill changed an acceptance status")
    if args.check and rewritten != text:
        raise SystemExit("coverage inventory ids drifted")
    if rewritten != text and not args.check:
        matrix_path.write_text(rewritten)
    print(f"map slots {sum(row['kind']=='map_slot' for row in after['rows'])} inventory ids {sum(len(row.get('inventory_ids') or []) for row in after['rows'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
