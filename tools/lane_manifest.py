#!/usr/bin/env python3
"""Reject overlapping lane paths, unowned hot files, and unknown dependencies.

Sequential handoff is allowed. Two lanes may list the same path when
depends_on orders them, so only one lane owns that path at a time.

tools/test_classes.json is shared test registration. Every lane lists it
and may add its own new test ids. The overlap check ignores that one path.

Packet bases come from the integration tip. --write-packets stamps that tip
into the manifest and the packets. --check-lane reads a changed-file list
and fails when a path is outside that lane's writable set.
"""
import argparse
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = PROJECT / "docs/plans/lane-manifest.json"
PACKET_DIR = PROJECT / "docs/validation/lane-packets"

# C.0 hot files, plus the Wave 0 review's re-owned paths and the Wave 1
# gate assignments. One lane owns each path at a time. depends_on is the handoff.
HOT_FILES = (
    "Source/battle/battle.lua",
    "Source/battle/battleScene.lua",
    "Source/battle/effects.lua",
    "Source/battle/moveSupport.lua",
    "Source/game/battleState.lua",
    "Source/game/trainerEvents.lua",
    "Source/ui/dialog.lua",
    "Source/ui/menu.lua",
    "Source/game/eventState.lua",
    "Source/game/endgameStory.lua",
    "Source/game/postgameStory.lua",
    "Source/game/pcState.lua",
    "Source/game/itemPCState.lua",
    "Source/game/pokedexState.lua",
    "Source/game/kantoAudio.lua",
    "Source/game/kantoScenes.lua",
    "Source/game/lateKantoStory.lua",
    "Source/data/lateKanto/scenes.json",
    "Source/domain/sessionCodec.lua",
    "Source/domain/gameSession.lua",
    "Source/domain/party.lua",
    "Source/domain/storage.lua",
    "Source/dev/harness.lua",
    "Source/dev/catalog.lua",
    "Source/dev/contracts.lua",
    "Source/main.lua",
    "Source/world/zone.lua",
    "Source/world/sourceMaps.lua",
    "Source/data/maps.lua",
)

# Assignments the Wave 1 gate named. Dropping one fails the checker.
REQUIRED_PATHS = (
    "Source/dev/ceruleanAmbientDialogueContracts.lua",
    "Source/dev/ceruleanCatalogContracts.lua",
    "Source/dev/ceruleanSceneContracts.lua",
    "Source/dev/ceruleanStoryContracts.lua",
    "Source/dev/comprehensiveCatalogContracts.lua",
    "Source/dev/fieldWorldContracts.lua",
    "Source/dev/grassCutContracts.lua",
    "Source/dev/kantoScenesContracts.lua",
    "Source/dev/pcContracts.lua",
    "Source/dev/pewterInstallContracts.lua",
    "Source/dev/scriptedNPCContracts.lua",
    "Source/dev/sourceMapActivationContracts.lua",
    "Source/dev/traitContracts.lua",
    "Source/dev/vermilionShipContracts.lua",
    "Source/dev/vermilionStoryFixture.lua",
    "tools/verify_moves/runtime_coverage.py",
    "tools/tests/test_runtime_move_coverage.py",
    "tools/references/runtime-move-coverage.json",
    "tools/tests/test_parcel_journey.py",
    "tools/tests/test_m1_batui.py",
    "tools/tests/test_pokedex_evidence.py",
    "tools/tests/test_lorelei_continue.py",
    "tools/tests/test_cinnabar_stay_motion.py",
    "tools/tests/test_pc_dex_ui.py",
    "tools/tests/test_m1_residency_plateau.py",
    "tools/tests/test_runtime_sdk_evidence.py",
    "tools/tests/save_recovery_scenarios/qualify.lua",
    "tools/fixtures/lorelei-1337/adventure.a.json",
    "tools/harness/save_recovery.py",
    "tools/harness/save_recovery_evidence.py",
    "tools/harness/cases/save-recovery.json",
    "tools/harness/scenarios/restart-save-continue.json",
    "tools/harness/scenarios/save-restart-viridian.json",
)

SHARED_REGISTRATION = (
    "tools/test_classes.json",
)

# Direct depends_on edges. File handoffs that already share a path are also
# caught by the overlap check when the edge is removed.
REQUIRED_EDGES = (
    ("M1-BATRULE", "M1-SAVE-A"),
    ("M1-ITEM", "M1-BATRULE"),
    ("M1-HELD", "M1-SAVE-A"),
    ("M1-HELD", "M1-ITEM"),
    ("M1-MOVE-BEHAVIOR", "M1-BATRULE"),
    ("M1-MOVE-BEHAVIOR", "M1-MOVE-DATA"),
    ("M1-ABILITY", "M1-MOVE-BEHAVIOR"),
    ("M1-JOURNEY", "M1-HARNESS"),
    ("M1-HALL", "M1-LEAGUE"),
    ("M1-MOVE-DATA", "W0-4c"),
    ("M1-SAVE-B", "M1-SAVE-A"),
    ("M2-C3", "M1-LEAGUE"),
    ("M2-E", "M2-C3"),
    ("M2-B-SAFFRON", "M1-RESIDENCY"),
    ("M2-C1", "M2-D1"),
)

BASE_COMMIT = re.compile(r"^[0-9a-f]{40}$")
CLASS_MAP = "tools/test_classes.json"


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


def shared_path(path):
    return any(matches(pattern, path) for pattern in SHARED_REGISTRATION)


def probes_for(pattern):
    if shared_path(pattern):
        return []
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
        if shared_path(point):
            continue
        for pattern in right_patterns:
            if shared_path(pattern):
                continue
            if matches(pattern, point):
                return point
    for point in right_points:
        if shared_path(point):
            continue
        for pattern in left_patterns:
            if shared_path(pattern):
                continue
            if matches(pattern, point):
                return point
    return None


def path_owners(lanes, paths):
    owners = {path: [] for path in paths}
    for lane in lanes:
        patterns = expand_writable(lane)
        for path in paths:
            if any(matches(pattern, path) for pattern in patterns):
                owners[path].append(lane["id"])
    return owners


def ownership_errors(lanes, graph, paths, label):
    errors = []
    for path, owners in path_owners(lanes, paths).items():
        if not owners:
            errors.append("unowned " + label + " " + path)
            continue
        for index, left in enumerate(owners):
            for right in owners[index + 1:]:
                if not ordered(graph, left, right):
                    errors.append(path + " has concurrent owners " + left + " and " + right)
    return errors


def current_tip(root=None):
    """The integration commit packets must name.

    A lane branch's own HEAD moves with every commit. The dispatch base does
    not, until integration itself moves and this command is run again.
    """
    root = root or PROJECT
    for ref in ("origin/integration/finish-game", "integration/finish-game", "HEAD"):
        result = subprocess.run(
            ["git", "rev-parse", "--verify", ref],
            cwd=root,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            continue
        sha = result.stdout.strip()
        if BASE_COMMIT.fullmatch(sha):
            return sha
    raise SystemExit("could not resolve the integration tip")


def stamp_text(text, tip):
    """Replace the one recorded base with the integration tip.

    The manifest stores that base once per lane and once in the source line.
    A second run with the same tip returns the same text.
    """
    if BASE_COMMIT.fullmatch(tip or "") is None:
        raise SystemExit("integration tip must be a 40-character commit")
    found = set(re.findall(r'"base": "([0-9a-f]{40})"', text))
    found.update(re.findall(r"packets based at ([0-9a-f]{40})", text))
    if not found:
        raise SystemExit("manifest has no base commit")
    if len(found) != 1:
        raise SystemExit("manifest bases disagree: " + ", ".join(sorted(found)))
    old = next(iter(found))
    if old == tip:
        return text
    return text.replace(old, tip)


def packet_errors(lanes, tip=None):
    errors = []
    for lane in lanes:
        lane_id = lane.get("id") or "?"
        base = lane.get("base")
        if not isinstance(base, str) or BASE_COMMIT.fullmatch(base) is None:
            errors.append(lane_id + " missing base commit")
        elif tip is not None and base != tip:
            errors.append(lane_id + " base is stale, expected " + tip)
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
        evidence = lane.get("evidence")
        expected = "lane-evidence/" + str(lane_id)
        if not isinstance(evidence, str) or not evidence.strip():
            errors.append(lane_id + " missing evidence destination")
        elif evidence != expected:
            errors.append(lane_id + " evidence destination must be " + expected)
    return errors


def registration_errors(lanes):
    errors = []
    for lane in lanes:
        lane_id = lane.get("id") or "?"
        if CLASS_MAP not in (lane.get("writable") or []):
            errors.append(lane_id + " missing class map registration")
    return errors


def test_path_errors(lanes):
    errors = []
    for lane in lanes:
        if lane.get("wave") != 1:
            continue
        found = False
        for pattern in expand_writable(lane):
            if pattern.startswith("tools/tests/"):
                found = True
        if not found:
            errors.append((lane.get("id") or "?") + " missing writable test path")
    return errors


def edge_errors(by_id):
    errors = []
    for lane_id, dep in REQUIRED_EDGES:
        lane = by_id.get(lane_id)
        if lane is None:
            errors.append("missing lane " + lane_id)
            continue
        if dep not in (lane.get("depends_on") or []):
            errors.append(lane_id + " missing dependency " + dep)
    return errors


def coverage_errors(data, by_id):
    routing = data.get("coverage_routing")
    if not isinstance(routing, dict):
        return ["missing coverage_routing"]
    errors = []
    kind_owner = routing.get("kind_owner")
    if not isinstance(kind_owner, dict):
        errors.append("coverage_routing missing kind_owner")
    elif kind_owner.get("species") != "M1-DEX-EVIDENCE":
        errors.append("coverage_routing species owner must be M1-DEX-EVIDENCE")
    system_owner = routing.get("system_owner")
    if not isinstance(system_owner, dict):
        errors.append("coverage_routing missing system_owner")
    elif system_owner.get("system:pokedex-availability") != "M1-PC-DEX-UI":
        errors.append("coverage_routing system:pokedex-availability owner must be M1-PC-DEX-UI")
    recognize = routing.get("recognize_lanes")
    if not isinstance(recognize, list) or not recognize:
        errors.append("coverage_routing missing recognize_lanes")
        recognize = []
    named = []
    if isinstance(kind_owner, dict):
        named.extend(kind_owner.values())
    if isinstance(system_owner, dict):
        named.extend(system_owner.values())
    named.extend(recognize)
    for owner in named:
        if owner not in by_id:
            errors.append("coverage_routing unknown lane " + str(owner))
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


def check_changed_files(data, lane_id, paths):
    """Paths from a pull request diff that this lane does not list as writable."""
    lane = next((item for item in (data.get("lanes") or []) if item.get("id") == lane_id), None)
    if lane is None:
        return ["unknown lane " + str(lane_id)]
    patterns = expand_writable(lane)
    errors = []
    for path in paths:
        if any(matches(pattern, path) for pattern in patterns):
            continue
        errors.append(lane_id + " cannot write " + path)
    return errors


def read_changed_files(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def check_manifest(data, tip=None):
    errors = []
    lanes = data.get("lanes") or []
    ids = [lane.get("id") for lane in lanes]
    if len(ids) != len(set(ids)) or any(not item for item in ids):
        errors.append("lane ids must be present and unique")
        return errors
    if tip is None:
        tip = current_tip()
    errors.extend(packet_errors(lanes, tip))
    errors.extend(registration_errors(lanes))
    errors.extend(test_path_errors(lanes))
    errors.extend(finding_errors(data))
    by_id = {lane["id"]: lane for lane in lanes}
    errors.extend(edge_errors(by_id))
    errors.extend(coverage_errors(data, by_id))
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
    errors.extend(ownership_errors(lanes, graph, HOT_FILES, "hot file"))
    errors.extend(ownership_errors(lanes, graph, REQUIRED_PATHS, "required path"))
    return errors


def render_packet(lane):
    packet = {
        "id": lane["id"],
        "wave": lane.get("wave"),
        "summary": lane.get("summary"),
        "base": lane.get("base"),
        "depends_on": list(lane.get("depends_on") or []),
        "acceptance": list(lane.get("acceptance") or []),
        "writable": list(lane.get("writable") or []),
        "evidence": lane.get("evidence"),
        "findings": lane.get("findings"),
    }
    return json.dumps(packet, indent=2) + "\n"


def check_packets(data, directory=None):
    directory = Path(directory or PACKET_DIR)
    errors = []
    expected = {}
    for lane in data.get("lanes") or []:
        lane_id = lane.get("id")
        if not lane_id:
            continue
        expected[lane_id + ".json"] = render_packet(lane)
    if not directory.is_dir():
        return ["missing packet directory " + str(directory)]
    present = {path.name: path.read_text(encoding="utf-8") for path in sorted(directory.glob("*.json"))}
    for name, text in expected.items():
        if name not in present:
            errors.append("missing packet " + name)
        elif present[name] != text:
            errors.append("stale packet " + name)
    for name in present:
        if name not in expected:
            errors.append("unexpected packet " + name)
    return errors


def write_packets(data, directory=None):
    directory = Path(directory or PACKET_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    expected = set()
    for lane in data.get("lanes") or []:
        name = lane["id"] + ".json"
        expected.add(name)
        (directory / name).write_text(render_packet(lane), encoding="utf-8")
    for path in directory.glob("*.json"):
        if path.name not in expected:
            path.unlink()
    return len(expected)


def load_manifest(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def self_test(path=None, packets=None):
    path = Path(path or DEFAULT_MANIFEST)
    data = load_manifest(path)
    problems = check_manifest(data)
    if problems:
        raise SystemExit("seed manifest failed:\n" + "\n".join(problems))
    packet_problems = check_packets(data, packets)
    if packet_problems:
        raise SystemExit("seed packets failed:\n" + "\n".join(packet_problems))
    overlap = copy.deepcopy(data)
    overlap["lanes"].append({
        "id": "PROBE-OVERLAP",
        "wave": 0,
        "writable": ["Source/main.lua", CLASS_MAP],
        "depends_on": [],
        "evidence": "lane-evidence/PROBE-OVERLAP",
        "acceptance": ["python3 -c pass"],
        "findings": 0,
    })
    overlap_problems = check_manifest(overlap)
    if not any("PROBE-OVERLAP" in item and "Source/main.lua" in item for item in overlap_problems):
        raise SystemExit("planted overlap was accepted")
    if not any("missing base commit" in item for item in overlap_problems):
        raise SystemExit("lane without a base commit was accepted")
    shared = copy.deepcopy(data)
    shared["lanes"].append({
        "id": "PROBE-SHARED",
        "wave": 0,
        "summary": "shared registration probe",
        "base": data["lanes"][0]["base"],
        "acceptance": ["python3 -c pass"],
        "writable": [CLASS_MAP],
        "depends_on": [],
        "evidence": "lane-evidence/PROBE-SHARED",
        "findings": 0,
    })
    shared_problems = check_manifest(shared)
    if any("PROBE-SHARED" in item and "overlaps" in item for item in shared_problems):
        raise SystemExit("shared class map was treated as exclusive:\n" + "\n".join(shared_problems))
    if shared_problems:
        raise SystemExit("shared class map probe failed:\n" + "\n".join(shared_problems))
    missing_dep = copy.deepcopy(data)
    missing_dep["lanes"][0]["depends_on"] = list(missing_dep["lanes"][0].get("depends_on") or []) + ["NO-SUCH-LANE"]
    if not any("NO-SUCH-LANE" in item for item in check_manifest(missing_dep)):
        raise SystemExit("unknown dependency was accepted")
    dropped_edge = copy.deepcopy(data)
    for lane in dropped_edge["lanes"]:
        if lane["id"] == "M1-BATRULE":
            lane["depends_on"] = [item for item in lane["depends_on"] if item != "M1-SAVE-A"]
    if not any("M1-BATRULE missing dependency M1-SAVE-A" in item for item in check_manifest(dropped_edge)):
        raise SystemExit("removed SAVE-A dependency was accepted")
    unowned = copy.deepcopy(data)
    for lane in unowned["lanes"]:
        lane["writable"] = [item for item in (lane.get("writable") or []) if item != "Source/data/maps.lua"]
    if not any("unowned hot file Source/data/maps.lua" in item for item in check_manifest(unowned)):
        raise SystemExit("unowned hot file was accepted")
    dropped_catalog = copy.deepcopy(data)
    for lane in dropped_catalog["lanes"]:
        lane["writable"] = [item for item in (lane.get("writable") or []) if item != "Source/dev/catalog.lua"]
    if not any("unowned hot file Source/dev/catalog.lua" in item for item in check_manifest(dropped_catalog)):
        raise SystemExit("unowned catalog.lua was accepted")
    dropped_batui = copy.deepcopy(data)
    for lane in dropped_batui["lanes"]:
        lane["writable"] = [item for item in (lane.get("writable") or []) if item != "tools/tests/test_m1_batui.py"]
    if not any("unowned required path tools/tests/test_m1_batui.py" in item for item in check_manifest(dropped_batui)):
        raise SystemExit("unowned BATUI test was accepted")
    dropped_dex = copy.deepcopy(data)
    for lane in dropped_dex["lanes"]:
        lane["writable"] = [item for item in (lane.get("writable") or []) if item != "tools/tests/test_pokedex_evidence.py"]
    if not any("unowned required path tools/tests/test_pokedex_evidence.py" in item for item in check_manifest(dropped_dex)):
        raise SystemExit("unowned dex evidence test was accepted")
    bare_tests = copy.deepcopy(data)
    for lane in bare_tests["lanes"]:
        if lane["id"] == "M1-BATUI":
            lane["writable"] = [item for item in lane["writable"] if not str(item).startswith("tools/tests/")]
    if not any("M1-BATUI missing writable test path" in item for item in check_manifest(bare_tests)):
        raise SystemExit("wave 1 lane without a test path was accepted")
    bare_map = copy.deepcopy(data)
    bare_map["lanes"][0]["writable"] = [item for item in bare_map["lanes"][0]["writable"] if item != CLASS_MAP]
    if not any(bare_map["lanes"][0]["id"] + " missing class map registration" in item for item in check_manifest(bare_map)):
        raise SystemExit("lane without class map registration was accepted")
    bare_evidence = copy.deepcopy(data)
    bare_evidence["lanes"][0]["evidence"] = ""
    if not any("missing evidence destination" in item for item in check_manifest(bare_evidence)):
        raise SystemExit("missing evidence destination was accepted")
    drifted = copy.deepcopy(data)
    drifted["lanes"][0]["findings"] = int(drifted["lanes"][0].get("findings") or 0) + 1
    if not any(item.startswith("findings ") for item in check_manifest(drifted)):
        raise SystemExit("findings total drift was accepted")
    tip = data["lanes"][0]["base"]
    stale = copy.deepcopy(data)
    stale["lanes"][0]["base"] = "0" * 40
    if not any("base is stale, expected " + tip in item for item in check_manifest(stale, tip)):
        raise SystemExit("stale base was accepted")
    stamped = stamp_text('{"base": "' + ("a" * 40) + '", "source": "packets based at ' + ("a" * 40) + '"}', "b" * 40)
    if stamped.count("b" * 40) != 2 or "a" * 40 in stamped:
        raise SystemExit("stamp did not replace the recorded base")
    if stamp_text(stamped, "b" * 40) != stamped:
        raise SystemExit("stamping the current tip changed the text")
    outside = check_changed_files(data, "M1-BATUI", [
        "Source/main.lua",
        CLASS_MAP,
        "Source/battle/battleScene.lua",
    ])
    if outside != ["M1-BATUI cannot write Source/main.lua"]:
        raise SystemExit("changed-file check mismatch: " + repr(outside))
    if check_changed_files(data, "NO-LANE", ["Source/main.lua"]) != ["unknown lane NO-LANE"]:
        raise SystemExit("unknown lane was accepted")
    print("lane_manifest self-test ok")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--packets", type=Path, default=PACKET_DIR)
    parser.add_argument("--base", help="integration tip to stamp; default is origin/integration/finish-game")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--write-packets", action="store_true")
    parser.add_argument("--check-lane", help="lane id checked against --changed-files")
    parser.add_argument("--changed-files", type=Path, help="newline-separated paths from a pull request diff")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test(args.manifest, args.packets)
    if args.check_lane or args.changed_files:
        if not args.check_lane or args.changed_files is None:
            print("check-lane and changed-files are required together")
            return 1
        data = load_manifest(args.manifest)
        problems = check_changed_files(data, args.check_lane, read_changed_files(args.changed_files))
        for item in problems:
            print(item)
        if problems:
            return 1
        print(args.check_lane + " changed files ok")
        return 0
    data = load_manifest(args.manifest)
    if args.write_packets:
        tip = args.base or current_tip()
        args.manifest.write_text(stamp_text(args.manifest.read_text(encoding="utf-8"), tip), encoding="utf-8")
        data = load_manifest(args.manifest)
        count = write_packets(data, args.packets)
        print("wrote " + str(count) + " packets at " + tip)
    problems = check_manifest(data)
    problems.extend(check_packets(data, args.packets))
    for item in problems:
        print(item)
    if problems:
        return 1
    print("lanes " + str(len(data["lanes"])) + " ok, findings " + str(data.get("findings_total")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
