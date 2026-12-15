#!/usr/bin/env python3
"""Publish shard rows without dropping the failure tail.

`tools/harness/shard_gates.py` stores the simulator log on each shard row
as `tail`. The admission report used by the gate comparison kept `error`
and left `tail` out, so an ordinary assertion survived only in the log.
This module copies that tail onto every published row.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

OUTCOMES = ("pass", "fail", "error", "timeout")
TAIL_LIMIT = 8000
CONTRACTS = (
    "cerulean-ambient-dialogue",
    "cerulean-catalog",
    "comprehensive-catalog",
    "field-world",
    "grass-cut",
    "cerulean-story",
    "pewterInstallContracts",
    "vermilion-ship",
    "kanto-scenes",
    "pc-ui",
    "scripted-npc",
    "source-map-activation",
    "specimen-sex-light-ball",
)
EXPORTERS = ("pewter", "cerulean", "vermilion", "midgame")
# Both pins set, measured on integration dba66688: 1571/12/57/7.
# GATE-C measured the pin gaps on the previous 1638-test suite. The 9 coverage
# tests added in GATE-B do not read either pin and passed, so only the pass
# counts move. The error and skip counts are that earlier measurement.
QUALIFIED_PURE_HOST = {"pass": 1571, "fail": 12, "error": 57, "skip": 7}
CACHE_ABSENT_PURE_HOST = {"pass": 1565, "fail": 9, "error": 66, "skip": 7}
PARCEL_UNSET_PURE_HOST = {"pass": 1571, "fail": 12, "error": 53, "skip": 11}


def host_requirements(environ=None, repo=None):
    """Whether this process can see the two pins pure-host needs.

    A missing gitignored verify_moves cache turns 9 tests into errors.
    An unset PARCEL_BUNDLE_SOURCE makes the 4 pinned parcel tests skip.
    """
    environ = os.environ if environ is None else environ
    repo = Path(repo) if repo is not None else Path(__file__).resolve().parents[1]
    revision = "2bf639e5572812a67d2b94903fdcb9d095f5aeb2"
    sources = repo / "tools" / "verify_moves" / "sources.json"
    if sources.is_file():
        try:
            revision = json.loads(sources.read_text(encoding="utf-8")).get("revision") or revision
        except ValueError:
            pass
    checkout = repo / "tools" / "verify_moves" / "cache" / "b2w2" / revision / "move_changelog.csv"
    shared_root = str(environ.get("POKEMON_ENV") or "").strip()
    shared = None
    if shared_root:
        shared = Path(shared_root) / "references" / "pokeapi" / "b2w2" / revision / "move_changelog.csv"
    cache_present = checkout.is_file() or (shared is not None and shared.is_file())
    if checkout.is_file():
        cache_path = str(checkout.parent)
    elif shared is not None and shared.is_file():
        cache_path = str(shared.parent)
    else:
        cache_path = str(checkout.parent)
    parcel = str(environ.get("PARCEL_BUNDLE_SOURCE") or "").strip()
    parcel_set = bool(parcel) and Path(parcel).is_dir()
    gaps = []
    if not cache_present:
        gaps.append(
            "verify_moves cache is missing. Nine pure-host tests error. "
            "1571 pass, 12 fail, 57 error, 7 skip becomes "
            "1565 pass, 9 fail, 66 error, 7 skip."
        )
    if not parcel_set:
        gaps.append(
            "PARCEL_BUNDLE_SOURCE is unset. Four pinned parcel tests skip. "
            "The pure-host reading becomes 1571 pass, 12 fail, 53 error, 11 skip."
        )
    return {
        "verify_moves_cache_present": cache_present,
        "verify_moves_cache": cache_path,
        "parcel_bundle_source_set": parcel_set,
        "PARCEL_BUNDLE_SOURCE": parcel if parcel_set else "",
        "qualified_pure_host": dict(QUALIFIED_PURE_HOST),
        "cache_absent_pure_host": dict(CACHE_ABSENT_PURE_HOST),
        "parcel_unset_pure_host": dict(PARCEL_UNSET_PURE_HOST),
        "gaps": gaps,
    }


def _log_text(row):
    output = row.get("output")
    if not output:
        return ""
    path = Path(output)
    log = path.parent / (path.name + ".log")
    if not log.is_file():
        return ""
    return log.read_text(errors="replace")


def _simulator_excerpt(output):
    """Boot and runtime lines that stdout never prints.

    A ready-handshake timeout's command log is one line. The cause sits in
    the simulator log as BOOTERROR or `not enough memory`.
    """
    if not output:
        return ""
    path = Path(output) / "simulator.log"
    if not path.is_file():
        return ""
    kept = []
    for line in path.read_text(errors="replace").splitlines():
        if "BOOTERROR" in line or "not enough memory" in line or "runtime error" in line:
            kept.append(line)
    return "\n".join(kept[-8:])


def kept_tail(row):
    """The shard tail, lengthened from the log when the log is still on disk."""
    recorded = str(row.get("tail") or "")
    logged = _log_text(row)
    if logged:
        tail = logged[-TAIL_LIMIT:]
    else:
        tail = recorded[-TAIL_LIMIT:]
    if recorded and recorded not in tail and not tail.endswith(recorded[-500:]):
        tail = (recorded + "\n" + tail)[-TAIL_LIMIT:]
    excerpt = _simulator_excerpt(row.get("output"))
    if excerpt and excerpt not in tail:
        tail = (tail + "\n" + excerpt)[-TAIL_LIMIT:]
        ending = recorded[-500:]
        if ending and ending not in tail:
            tail = (ending + "\n" + excerpt)[-TAIL_LIMIT:]
    return tail


def _outcome(row, tail):
    error = str(row.get("error") or "")
    code = row.get("returncode")
    blob = (error + "\n" + tail).lower()
    if code == -9 or "deadline before launch" in blob or "not started before deadline" in blob:
        return "timeout"
    if "ready handshake timed out" in blob or "command timed out" in blob:
        return "timeout"
    if code is None:
        return "error"
    if code == 0 and row.get("ok") is True:
        return "pass"
    if code == 0 and row.get("ok") is False:
        return "fail"
    return "fail"


def _detail(error, tail):
    if error:
        return error.splitlines()[-1][:300]
    lines = [line.strip() for line in tail.splitlines() if line.strip()]
    if not lines:
        return ""
    for line in reversed(lines):
        if (
            "Error" in line
            or "error:" in line
            or "assertion failed" in line
            or "not enough memory" in line
            or "unknown canonical" in line
        ):
            return line[:300]
    return lines[-1][:300]


def assemble_row(row, revision):
    """One gate row. `tail` is the shard diagnostic, not the short `error`."""
    tail = kept_tail(row)
    recorded = str(row.get("tail") or "")
    if recorded and recorded not in tail and not tail.endswith(recorded[-500:]):
        raise RuntimeError("shard tail dropped for " + str(row.get("name")))
    error = str(row.get("error") or "")
    kind = row["kind"]
    name = row["name"]
    return {
        "id": kind + ":" + name,
        "class": "device",
        "kind": kind,
        "name": name,
        "revision": revision,
        "outcome": _outcome(row, tail),
        "seconds": row.get("seconds"),
        "returncode": row.get("returncode"),
        "error": error,
        "detail": _detail(error, tail),
        "tail": tail,
    }


def assemble_report(rows, revision):
    return {
        "revision": revision,
        "environment": host_requirements(),
        "tests": [assemble_row(row, revision) for row in rows],
    }


def run_commands(project, output, commands, timeout="120", ready="90", frames="1800"):
    """One Simulator, one command list. A new process, so the pool starts empty."""
    project = Path(project)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise SystemExit("shard output already exists: " + str(output))
    command = list(commands)
    sdk = os.environ.get("PLAYDATE_SDK_PATH") or str(Path.home() / "Developer/PlaydateSDK")
    argv = [
        sys.executable, str(project / "tools/harness/run.py"),
        "--sdk", sdk,
        "--output", str(output),
        "--timeout", timeout,
        "--ready-timeout", ready,
        "--max-frames", frames,
        *command,
    ]
    env = os.environ.copy()
    env["PLAYDATE_SDK_PATH"] = sdk
    env["PATH"] = str(Path(sdk) / "bin") + os.pathsep + env.get("PATH", "")
    env["DISPLAY"] = env.get("DISPLAY") or ":99"
    env["PYTHONPATH"] = str(project) + os.pathsep + env.get("PYTHONPATH", "")
    log = output.parent / (output.name + ".log")
    started = time.time()
    with log.open("w") as handle:
        process = subprocess.Popen(argv, cwd=project, stdout=handle, stderr=subprocess.STDOUT, env=env)
        try:
            code = process.wait(timeout=int(timeout) + int(ready) + 60)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            code = -9
    text = log.read_text(errors="replace")
    row = {
        "returncode": code,
        "ok": code == 0,
        "seconds": round(time.time() - started, 1),
        "output": str(output),
        "tail": text[-TAIL_LIMIT:],
    }
    if code != 0 and "not enough memory" in text.lower():
        row["error"] = "not enough memory"
    row["commands"] = command
    row["environment"] = host_requirements()
    return row


def run_shard(project, kind, name, output):
    """Launch one shard with the named tree's run.py. Same limits as shard_gates."""
    if kind == "contracts":
        commands = ["contracts " + name]
        timeout, ready, frames = "120", "90", "1800"
    elif kind == "catalog":
        commands = ["catalog " + name]
        timeout, ready, frames = "600", "180", "18000"
    else:
        raise SystemExit("unknown shard kind " + kind)
    row = run_commands(project, output, commands, timeout, ready, frames)
    row["kind"] = kind
    row["name"] = name
    return row


PROBE_NAMES = ("scripted-npc", "specimen-sex-light-ball", "pc-ui")


def _scores(output):
    scores = []
    for path in sorted(Path(output).glob("*-result.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for entry in data.get("results") or []:
            contracts = entry.get("contracts") or {}
            if contracts:
                scores.append({
                    "passed": contracts.get("passed"),
                    "failed": contracts.get("failed"),
                    "ok": contracts.get("ok"),
                })
    return scores


def probe_conditions(root, project):
    """Vary grouping, catalog, and heap for the three SAVE-A passes.

    Isolated is the shard_gates command: one named suite, one process.
    Grouped sends the three names in one process. Catalog-then-contract
    runs an exporter and then one suite without exiting. After-catalog
    starts a fresh process once the exporter process has exited.
    """
    root = Path(root)
    project = Path(project)
    rows = []

    def one(label, commands, timeout="120", ready="90", frames="1800"):
        output = root / label
        print(label, commands, flush=True)
        row = run_commands(project, output, commands, timeout, ready, frames)
        row["label"] = label
        row["scores"] = _scores(output)
        rows.append(row)
        (root / "probe.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        print(f"{label}: {'PASS' if row['ok'] else 'FAIL'} {row['seconds']} {row.get('error', '')}", flush=True)
        return row

    for name in PROBE_NAMES:
        one("isolated-" + name, ["contracts " + name])
    one("grouped-three", ["contracts " + name for name in PROBE_NAMES], timeout="180", frames="5400")
    one("catalog-then-scripted-npc", ["catalog pewter", "contracts scripted-npc"], timeout="180", ready="90", frames="1800")
    one("after-catalog-isolated-pc-ui", ["contracts pc-ui"])
    return rows


def self_test():
    assertion = "dev/kantoScenes.lua:88: assertion failed! shared scene missing"
    traceback = "\n".join([
        "runtime error: dev/harness.lua:559: runtime contracts failed",
        assertion,
        "stack traceback:",
        "\tdev/contracts.lua:476: in function 'run'",
    ])
    dropped = {
        "kind": "contracts",
        "name": "kanto-scenes",
        "returncode": 1,
        "ok": False,
        "seconds": 19.2,
        "error": "not enough memory",
        "tail": traceback,
    }
    published = assemble_row(dropped, "67c8f0a9")
    if published["tail"] != traceback:
        raise SystemExit("failure tail was replaced or truncated")
    if assertion not in published["tail"]:
        raise SystemExit("assertion line missing from published tail")
    if published["error"] != "not enough memory":
        raise SystemExit("short error was not retained beside the tail")
    if published["outcome"] != "fail":
        raise SystemExit("non-zero contract became " + published["outcome"])
    error_only = {"id": published["id"], "error": published["error"]}
    if assertion in json.dumps(error_only):
        raise SystemExit("self-test fixture no longer shows the dropped-tail bug")
    ordinary = {
        "kind": "contracts",
        "name": "pc-ui",
        "returncode": 1,
        "ok": False,
        "seconds": 22.0,
        "tail": "dev/pcState.lua:53: assertion failed! storage codec",
    }
    ordinary_row = assemble_row(ordinary, "b456876f")
    if "storage codec" not in ordinary_row["tail"]:
        raise SystemExit("ordinary failure tail was dropped")
    if ordinary_row["detail"].find("storage codec") < 0:
        raise SystemExit("detail did not surface the tail line")
    passed = assemble_row({
        "kind": "contracts", "name": "scripted-npc", "returncode": 0, "ok": True, "seconds": 18.0, "tail": "",
    }, "67c8f0a9")
    if passed["outcome"] != "pass" or passed["tail"] != "":
        raise SystemExit("pass row changed")
    timed = assemble_row({
        "kind": "contracts", "name": "cerulean-story", "returncode": -9, "ok": False,
        "tail": "ready handshake timed out",
    }, "b456876f")
    if timed["outcome"] != "timeout" or "ready handshake" not in timed["tail"]:
        raise SystemExit("timeout tail was dropped")
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "contracts-scripted-npc"
        output.mkdir()
        (output / "simulator.log").write_text(
            "BOOTTRACE\t1\tboot.begin\n"
            "BOOTERROR\tdev/catalog.lua:177: not enough memory\n",
            encoding="utf-8",
        )
        (output.parent / (output.name + ".log")).write_text(
            "ready handshake timed out\nEvidence: " + str(output) + "\n",
            encoding="utf-8",
        )
        booted = assemble_row({
            "kind": "contracts",
            "name": "scripted-npc",
            "returncode": 1,
            "ok": False,
            "seconds": 103.9,
            "output": str(output),
            "tail": "ready handshake timed out",
        }, "b456876f")
        if "dev/catalog.lua:177: not enough memory" not in booted["tail"]:
            raise SystemExit("boot error was left out of the timeout tail")
        if "ready handshake timed out" not in booted["tail"]:
            raise SystemExit("timeout line was replaced by the simulator excerpt")
        if "not enough memory" not in booted["detail"]:
            raise SystemExit("detail kept the handshake line and hid the boot error")
    report = assemble_report([dropped, ordinary], "67c8f0a9")
    if [row["tail"] for row in report["tests"]] != [traceback, ordinary["tail"]]:
        raise SystemExit("report assembly dropped a tail")
    if report["environment"]["qualified_pure_host"] != QUALIFIED_PURE_HOST:
        raise SystemExit("report omitted the qualified pure-host reading")
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        bare = host_requirements(environ={}, repo=root)
        if bare["verify_moves_cache_present"] or bare["parcel_bundle_source_set"]:
            raise SystemExit("empty environment looked provisioned")
        if not any("Nine pure-host tests error" in gap for gap in bare["gaps"]):
            raise SystemExit("missing cache was not named")
        if not any("Four pinned parcel tests skip" in gap for gap in bare["gaps"]):
            raise SystemExit("unset parcel source was not named")
        if bare["cache_absent_pure_host"]["error"] != 66 or bare["parcel_unset_pure_host"]["skip"] != 11:
            raise SystemExit("recorded pure-host shifts changed")
        cache = root / "tools" / "verify_moves" / "cache" / "b2w2" / "rev" / "move_changelog.csv"
        sources = root / "tools" / "verify_moves" / "sources.json"
        sources.parent.mkdir(parents=True)
        sources.write_text(json.dumps({"revision": "rev"}), encoding="utf-8")
        cache.parent.mkdir(parents=True)
        cache.write_text("move_id\n", encoding="utf-8")
        parcel = root / "parcel"
        parcel.mkdir()
        ready = host_requirements(
            environ={"PARCEL_BUNDLE_SOURCE": str(parcel)},
            repo=root,
        )
        if ready["gaps"] or not ready["verify_moves_cache_present"] or not ready["parcel_bundle_source_set"]:
            raise SystemExit("present pins still looked missing: " + json.dumps(ready["gaps"]))
    print("shard_gates_report self-test ok")
    return 0


def run_plan(root, trees, catalog_revision):
    """Run the admission contracts on each tree, and the four exporters once."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    written = []
    for revision, project in trees:
        folder = root / revision
        folder.mkdir(parents=True, exist_ok=True)
        rows = []
        for name in CONTRACTS:
            output = folder / ("contracts-" + name)
            print(f"[{revision}] contracts {name}", flush=True)
            row = run_shard(project, "contracts", name, output)
            rows.append(row)
            print(f"{name}: {'PASS' if row['ok'] else 'FAIL'} {row['seconds']}", flush=True)
            (folder / "shards.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        if revision == catalog_revision:
            for name in EXPORTERS:
                output = folder / ("catalog-" + name)
                print(f"[{revision}] catalog {name}", flush=True)
                row = run_shard(project, "catalog", name, output)
                rows.append(row)
                print(f"catalog {name}: {'PASS' if row['ok'] else 'FAIL'} {row['seconds']}", flush=True)
                (folder / "shards.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        report = assemble_report(rows, revision)
        (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        written.append(folder / "report.json")
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--assemble", type=Path, help="shards JSON list to publish")
    parser.add_argument("--revision", default="")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--probe", type=Path, help="directory for the grouping/catalog/heap probe")
    parser.add_argument("--project", type=Path, default=Path("."))
    parser.add_argument("--run", type=Path, help="evidence directory for a paired revision run")
    parser.add_argument("--tree", action="append", default=[], help="revision=/path/to/worktree")
    parser.add_argument("--catalog-revision", default="")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.probe is not None:
        probe_conditions(args.probe, args.project)
        return 0
    if args.run is not None:
        if not args.tree or not args.catalog_revision:
            print("--run needs --tree revision=path and --catalog-revision", file=sys.stderr)
            return 2
        trees = []
        for item in args.tree:
            revision, _, path = item.partition("=")
            if not revision or not path:
                print("bad --tree " + item, file=sys.stderr)
                return 2
            trees.append((revision, Path(path)))
        for path in run_plan(args.run, trees, args.catalog_revision):
            print(path)
        return 0
    if args.assemble is None or args.output is None or not args.revision:
        print("pass --self-test, or --assemble, --revision, and --output", file=sys.stderr)
        return 2
    rows = json.loads(args.assemble.read_text(encoding="utf-8"))
    payload = assemble_report(rows, args.revision)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    missing = [row["id"] for row in payload["tests"] if row["outcome"] != "pass" and not row["tail"]]
    if missing:
        print("published failure without a tail: " + ", ".join(missing), file=sys.stderr)
        return 1
    print(json.dumps({"revision": args.revision, "tests": len(payload["tests"])}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
