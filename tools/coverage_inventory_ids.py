"""Name the world inventory entries a coverage map slot already covers.

A map slot names its pokered map entry. When that source map is installed,
the same row also names the warps and the other inventory entries on it.
Excluded slots stay unnamed. Nothing here changes an acceptance status.
"""
from tools.check_coverage_matrix import exclusion_reason


def installed_map_ids(source_maps):
    return {row["id"] for row in source_maps["maps"].values()}


def ids_for_map(constant, entries, installed):
    map_id = f"pokered:{constant}"
    covers_children = map_id in installed
    chosen = []
    for entry in entries:
        on_map = entry.get("map") == constant or entry.get("id") == map_id
        if not on_map or exclusion_reason(entry):
            continue
        is_map = entry.get("category") == "map" or entry.get("id") == map_id
        if is_map or covers_children:
            chosen.append(entry["id"])
    return sorted(set(chosen))
