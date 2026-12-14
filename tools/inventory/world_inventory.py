"""Build docs/validation/inventory-world.json from pinned pokered, then join SourceEvents.

The inventory is derived from the pokered tree. SourceEvents is consulted only
afterwards, to record whether each derived id is bound.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from world_asm import REVISION, read_text, records, strip_comment
from world_extract import build_entries

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "docs/validation/inventory-world.json"
EVENTS = ROOT / "Source/data/sourceEvents.json"


def pokered_root(path):
    root = Path(path or os.environ.get("POKERED_REFERENCE_DIR") or os.environ.get("KANTO_REFERENCE") or Path.home() / "Developer/Pokemon-PlayDate-env/pokered")
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if head != REVISION:
        raise SystemExit(f"pokered HEAD {head} != {REVISION}")
    return root


def binding_table():
    document = json.loads(EVENTS.read_text(encoding="utf-8"))
    if document.get("source_revision") != REVISION:
        raise SystemExit("SourceEvents source_revision does not match the pinned pokered revision")
    return document["events"]


def attach_bindings(entries, events):
    unmatched = dict(events)
    bound = 0
    by_id = {entry["id"]: entry for entry in entries}
    for entry in entries:
        found = unmatched.pop(entry["id"], None)
        if found is None:
            entry["binding"] = {"bound": False}
            continue
        bound += 1
        entry["binding"] = {
            "bound": True,
            "source_event_id": entry["id"],
            "kind": found.get("kind"),
            "content": found.get("content"),
            "match": "id",
        }
    for key, value in list(unmatched.items()):
        parts = key.split(":")
        if len(parts) < 3 or parts[2] != "script":
            continue
        map_id = parts[1]
        hosts = [
            entry for entry in entries
            if entry.get("map") == map_id and ":script:" in entry["id"] and entry["category"] in {"gift", "one_shot_reward"}
        ]
        host = hosts[0] if len(hosts) == 1 else by_id.get(f"pokered:{map_id}")
        if host is None:
            continue
        unmatched.pop(key)
        bound += 1
        if host["binding"]["bound"]:
            host.setdefault("script_bindings", []).append({
                "source_event_id": key,
                "kind": value.get("kind"),
                "content": value.get("content"),
            })
            continue
        host["binding"] = {
            "bound": True,
            "source_event_id": key,
            "kind": value.get("kind"),
            "content": value.get("content"),
            "match": "map_script",
        }
    leftovers = [
        {"id": key, "kind": value.get("kind"), "content": value.get("content")}
        for key, value in sorted(unmatched.items())
    ]
    return bound, leftovers


def cross_check(root, entries):
    """Recount structural macros with a second pass that does not use the entry builder."""
    constants = records(read_text(root, "constants/map_constants.asm"), "map_const")
    warps = signs = objects = trainers = 0
    for relative in _object_files(root):
        lines = read_text(root, relative)
        warps += len(records(lines, "warp_event"))
        signs += len(records(lines, "bg_event"))
        for row in records(lines, "object_event"):
            objects += 1
            if len(row["args"]) == 8 and row["args"][6].startswith("OPP_"):
                trainers += 1
    hidden_items = sum(1 for line in read_text(root, "data/events/hidden_events.asm") if strip_comment(line).startswith("hidden_event") and "HiddenItems," in strip_comment(line))
    hidden_coins = sum(1 for line in read_text(root, "data/events/hidden_coins.asm") if strip_comment(line).startswith("hidden_coin "))
    by_category = Counter(entry["category"] for entry in entries)
    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)):
        dupes = [key for key, count in Counter(ids).items() if count > 1]
        raise SystemExit("duplicate inventory ids: " + ", ".join(dupes[:12]))
    checks = {
        "map_const": (len(constants), by_category["map"]),
        "warp_event": (warps, sum(1 for entry in entries if entry["category"] == "exit" and entry["kind"] in {"warp", "puzzle_warp"})),
        "bg_event": (signs, sum(1 for entry in entries if entry["category"] == "sign" and entry["kind"] == "bg_event")),
        "opp_object": (trainers, sum(1 for entry in entries if str(entry.get("trainer_class", "")).startswith("OPP_"))),
        "hidden_items": (hidden_items, by_category["hidden_item"]),
        "hidden_coins": (hidden_coins, by_category["hidden_coin"]),
    }
    for name, (left, right) in checks.items():
        if left != right:
            raise SystemExit(f"cross-check {name} failed: pokered {left} != inventory {right}")
    if hidden_items != 54 or hidden_coins != 12:
        raise SystemExit(f"pinned hidden totals drifted: items {hidden_items}, coins {hidden_coins}")
    if objects != sum(1 for entry in entries if ":objects:" in entry["id"]):
        raise SystemExit(f"object rows {objects} != object ids")
    return {"object_rows": objects, "checks": {name: left for name, (left, _right) in checks.items()}}


def _object_files(root):
    folder = Path(root) / "data/maps/objects"
    return [f"data/maps/objects/{path.name}" for path in sorted(folder.glob("*.asm"))]


def document_for(root):
    entries, meta = build_entries(root)
    entries = [_clean(entry) for entry in entries]
    entries.sort(key=lambda entry: entry["id"])
    events = binding_table()
    bound_events, unmatched = attach_bindings(entries, events)
    verified = cross_check(root, entries)
    by_category = dict(sorted(Counter(entry["category"] for entry in entries).items()))
    by_kind = dict(sorted(Counter(f"{entry['category']}:{entry['kind']}" for entry in entries).items()))
    bound = sum(1 for entry in entries if entry["binding"]["bound"])
    payload = {
        "schema": 1,
        "source_revision": REVISION,
        "version": "blue",
        "derived_from": "pokered",
        "bindings_from": "Source/data/sourceEvents.json",
        "counts": {
            "entries": len(entries),
            "by_category": by_category,
            "by_kind": by_kind,
            "bound": bound,
            "bound_events": bound_events,
            "unbound": len(entries) - bound,
            "unmatched_bindings": len(unmatched),
            "pokered": verified["checks"],
            "object_rows": verified["object_rows"],
            "city_maps": meta["cities"],
        },
        "unmatched_bindings": unmatched,
        "entries": entries,
    }
    return payload


def _clean(entry):
    return {key: value for key, value in entry.items() if value is not None}


def dumps(payload):
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def main(argv):
    parser = argparse.ArgumentParser(description="Derive the world inventory from pinned pokered and join SourceEvents.")
    parser.add_argument("--pokered", help="Pinned pokered checkout. Defaults to POKERED_REFERENCE_DIR.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true", help="Fail if the generated document differs from --output.")
    parser.add_argument("--stdout", action="store_true", help="Write the document to stdout instead of --output.")
    args = parser.parse_args(argv)
    payload = document_for(pokered_root(args.pokered))
    text = dumps(payload)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        current = args.output.read_text(encoding="utf-8") if args.output.is_file() else ""
        if current != text:
            raise SystemExit(f"inventory drift: {args.output} does not match the generator ({digest})")
        print(f"inventory matches {args.output} sha256 {digest}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output} entries={payload['counts']['entries']} bound={payload['counts']['bound']} sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
