#!/usr/bin/env python3
"""Reject overlapping lane paths, unowned hot files, and unknown dependencies.

Sequential handoff is allowed. Two lanes may list the same path when
depends_on orders them, so only one lane owns that path at a time.
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = PROJECT / "docs/plans/lane-manifest.json"

# C.0 hot files, plus the Wave 0 review's re-owned paths.
# One lane owns each path at a time. depends_on is the handoff.
HOT_FILES = (
    "Source/battle/battle.lua",
    "Source/battle/battleScene.lua",
    "Source/battle/effects.lua",
    "Source/battle/moveSupport.lua",
    "Source/ui/dialog.lua",
    "Source/game/eventState.lua",
    "Source/game/endgameStory.lua",
    "Source/game/postgameStory.lua",
    "Source/game/itemPCState.lua",
    "Source/game/pokedexState.lua",
    "Source/game/kantoAudio.lua",
    "Source/domain/sessionCodec.lua",
    "Source/domain/gameSession.lua",
    "Source/main.lua",
    "Source/world/zone.lua",
    "Source/data/maps.lua",
)

BASE_COMMIT = re.compile(r"^[0-9a-f]{40}$")


def brace_expand(pattern):
    match = re.search(r"\{([^{}]+)\}", pattern)
    if not match:
        return [pattern]
    expanded = []
    for part in match.group(1).split(","):
        piece = pattern[:match.start()] + part.strip() + pattern[match.end():]
        expanded.extend(brace_expand(piece))
    return expanded


def pattern_regex(pattern):
    escaped = re.escape(pattern)
    escaped = escaped.replace(r"\*\*", "\x00")
    escaped = escaped.replace(r"\*", "[^/]*")
    escaped = escaped.replace("\x00", ".*")
    return re.compile("^" + escaped + "$")


def matches(pattern, path):
    return pattern_regex(pattern).fullmatch(path) is not None


def probes_for(pattern):
    if not any(mark in pattern for mark in "*?["):
        return [pattern]
    return [pattern.replace("**", "PROBE/DIR").replace("*", "PROBE")]


def expand_writable(lane):
    patterns = []
    for raw in lane.get("writable") or []:
        patterns.extend(brace_expand(raw))
    return patterns


def reaches(graph, start, goal):
    seen = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node) or [])
    return False


def ordered(graph, left, right):
    return reaches(graph, left, right) or reaches(graph, right, left)


def cycles(graph):
    color = {}
    found = []

    def visit(node, stack):
        color[node] = 1
        stack.append(node)
        for nxt in graph.get(node) or []:
            if color.get(nxt) == 1:
                found.append(nxt)
            elif color.get(nxt) != 2:
                visit(nxt, stack)
        stack.pop()
        color[node] = 2

    for node in graph:
        if color.get(node) != 2:
            visit(node, [])
    return found


def lanes_overlap(left_patterns, right_patterns):
    left_points = [point for pattern in left_patterns for point in probes_for(pattern)]
    right_points = [point for pattern in right_patterns for point in probes_for(pattern)]
    for point in left_points:
        for pattern in right_patterns:
            if matches(pattern, point):
                return point
    for point in right_points:
        for pattern in left_patterns:
            if matches(pattern, point):
                return point
    return None


def hot_owners(lanes):
    owners = {path: [] for path in HOT_FILES}
    for lane in lanes:
        patterns = expand_writable(lane)
        for path in HOT_FILES:
            if any(matches(pattern, path) for pattern in patterns):
                owners[path].append(lane["id"])
    return owners


def packet_errors(lanes):
    errors = []
    for lane in lanes:
        lane_id = lane.get("id") or "?"
        base = lane.get("base")
        if not isinstance(base, str) or BASE_COMMIT.fullmatch(base) is None:
            errors.append(lane_id + " missing base commit")
        commands = lane.get("acceptance")
        if (
            not isinstance(commands, list)
            or not commands
            or not all(isinstance(item, str) and item.strip() for item in commands)
        ):
            errors.append(lane_id + " missing acceptance commands")
        count = lane.get("findings")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            errors.append(lane_id + " missing findings count")
    return errors


def finding_errors(data):
    """The recorded counts are the coverage punch list at this base."""
    errors = []
    total = data.get("findings_total")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        errors.append("missing findings_total")
        return errors
    counted = 0
    for lane in data.get("lanes") or []:
        count = lane.get("findings")
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
            counted += count
    if counted != total:
        errors.append("findings " + str(counted) + " != findings_total " + str(total))
    return errors


def check_manifest(data):
    errors = []
    lanes = data.get("lanes") or []
    ids = [lane.get("id") for lane in lanes]
    if len(ids) != len(set(ids)) or any(not item for item in ids):
        errors.append("lane ids must be present and unique")
        return errors
    errors.extend(packet_errors(lanes))
    errors.extend(finding_errors(data))
    by_id = {lane["id"]: lane for lane in lanes}
    graph = {}
    for lane in lanes:
        deps = lane.get("depends_on") or []
        for dep in deps:
            if dep not in by_id:
                errors.append(lane["id"] + " depends on unknown lane " + dep)
        graph[lane["id"]] = list(deps)
    for node in cycles(graph):
        errors.append("dependency cycle through " + node)
    patterns = {lane["id"]: expand_writable(lane) for lane in lanes}
    names = [lane["id"] for lane in lanes]
    for index, left in enumerate(names):
        for right in names[index + 1:]:
            shared = lanes_overlap(patterns[left], patterns[right])
            if shared and not ordered(graph, left, right):
                errors.append(left + " overlaps " + right + " at " + shared)
    for path, owners in hot_owners(lanes).items():
        if not owners:
            errors.append("unowned hot file " + path)
            continue
        for index, left in enumerate(owners):
            for right in owners[index + 1:]:
                if not ordered(graph, left, right):
                    errors.append(path + " has concurrent owners " + left + " and " + right)
    return errors


def load_manifest(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def self_test(path=None):
    path = Path(path or DEFAULT_MANIFEST)
    data = load_manifest(path)
    problems = check_manifest(data)
    if problems:
        raise SystemExit("seed manifest failed:\n" + "\n".join(problems))
    overlap = copy.deepcopy(data)
    overlap["lanes"].append({
        "id": "PROBE-OVERLAP",
        "writable": ["Source/main.lua"],
        "depends_on": [],
    })
    overlap_problems = check_manifest(overlap)
    if not any("PROBE-OVERLAP" in item and "Source/main.lua" in item for item in overlap_problems):
        raise SystemExit("planted overlap was accepted")
    if not any("missing base commit" in item for item in overlap_problems):
        raise SystemExit("lane without a base commit was accepted")
    missing_dep = copy.deepcopy(data)
    missing_dep["lanes"][0]["depends_on"] = list(missing_dep["lanes"][0].get("depends_on") or []) + ["NO-SUCH-LANE"]
    if not any("NO-SUCH-LANE" in item for item in check_manifest(missing_dep)):
        raise SystemExit("unknown dependency was accepted")
    unowned = copy.deepcopy(data)
    for lane in unowned["lanes"]:
        lane["writable"] = [item for item in (lane.get("writable") or []) if item != "Source/data/maps.lua"]
    if not any("unowned hot file Source/data/maps.lua" in item for item in check_manifest(unowned)):
        raise SystemExit("unowned hot file was accepted")
    drifted = copy.deepcopy(data)
    drifted["lanes"][0]["findings"] = int(drifted["lanes"][0].get("findings") or 0) + 1
    if not any(item.startswith("findings ") for item in check_manifest(drifted)):
        raise SystemExit("findings total drift was accepted")
    print("lane_manifest self-test ok")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test(args.manifest)
    problems = check_manifest(load_manifest(args.manifest))
    for item in problems:
        print(item)
    if problems:
        return 1
    data = load_manifest(args.manifest)
    print("lanes " + str(len(data["lanes"])) + " ok, findings " + str(data.get("findings_total")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
