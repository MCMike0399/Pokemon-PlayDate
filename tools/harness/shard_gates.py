#!/usr/bin/env python3
"""Run each contract suite and each catalog exporter in its own Simulator.

The 16 MiB pool resets because every shard is a new process. This does not
raise MallocPoolSize, lower a budget, or mark a failure as expected.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
EXPORTERS = ("pewter", "cerulean", "vermilion", "midgame")
REGISTER = re.compile(r'Contracts\.register\(\s*"([^"]+)"')
INCOMPLETE_ERRORS = {
    "not started before deadline",
    "deadline before launch",
    "catalog.json missing",
}


def lua_register_names(text):
    names = []
    for line in text.splitlines():
        code = line.split("--", 1)[0]
        names.extend(REGISTER.findall(code))
    return names


def registration_files(project):
    """Live registration sites: the harness import list and Source."""
    project = Path(project)
    files = [project / "tools/harness/dev_imports.lua"]
    source = project / "Source"
    if source.is_dir():
        files.extend(sorted(source.rglob("*.lua")))
    harness = project / "tools/harness"
    if harness.is_dir():
        for path in sorted(harness.rglob("*.lua")):
            if path.name != "dev_imports.lua":
                files.append(path)
    return [path for path in files if path.is_file()]


def discovered_contract_suites(project=None):
    project = Path(project or PROJECT)
    names = []
    origins = {}
    for path in registration_files(project):
        for name in lua_register_names(path.read_text(encoding="utf-8")):
            names.append(name)
            origins.setdefault(name, []).append(str(path.relative_to(project)))
    duplicates = sorted(name for name, places in origins.items() if len(places) > 1 or names.count(name) > 1)
    if duplicates:
        detail = ", ".join(name + " in " + " ".join(origins[name]) for name in duplicates)
        raise SystemExit("duplicate contract suite registration: " + detail)
    return names


def suite_names():
    return discovered_contract_suites(PROJECT)


def row_problems(row):
    """A row without a return code is incomplete, including ok=True."""
    problems = []
    error = str(row.get("error") or "")
    tail = str(row.get("tail") or "")
    code = row.get("returncode")
    timed = code == -9 or "timeout" in error.lower() or "timed out" in tail.lower()
    if timed:
        problems.append("timed-out")
    missing_code = "returncode" not in row or code is None
    if "timed-out" not in problems and (error in INCOMPLETE_ERRORS or missing_code):
        problems.append("incomplete")
    return problems


def reconcile_rows(expected, rows, kind):
    """Fail on missing, duplicate, incomplete, timed-out, or unexpected rows."""
    problems = []
    seen = {}
    for row in rows:
        if row.get("kind") != kind:
            continue
        name = row.get("name")
        seen.setdefault(name, []).append(row)
    for name, group in sorted(seen.items()):
        if name not in expected:
            problems.append({"name": name, "kind": kind, "problem": "unexpected"})
        if len(group) > 1:
            problems.append({"name": name, "kind": kind, "problem": "duplicate"})
        for row in group:
            for problem in row_problems(row):
                problems.append({"name": name, "kind": kind, "problem": problem})
    for name in expected:
        if name not in seen:
            problems.append({"name": name, "kind": kind, "problem": "missing"})
    return problems


def compare_exit(report):
    if not report or any(not row.get("ok") for row in report):
        return 1
    return 0


def self_test():
    names = discovered_contract_suites(PROJECT)
    if "postgame-statics" not in names:
        raise SystemExit("postgame-statics was not discovered")
    if len(names) < 130:
        raise SystemExit("expected the dev_imports suites plus postgame-statics, got %s" % len(names))
    if compare_exit([{"ok": True}, {"ok": True}]) != 0:
        raise SystemExit("clean catalog compare did not pass")
    if compare_exit([{"ok": False}]) != 1:
        raise SystemExit("catalog regression did not fail")
    if compare_exit([]) != 1:
        raise SystemExit("empty catalog compare did not fail")
    expected = ["alpha", "beta"]
    clean = [
        {"kind": "contracts", "name": "alpha", "ok": True, "returncode": 0},
        {"kind": "contracts", "name": "beta", "ok": True, "returncode": 0},
    ]
    if reconcile_rows(expected, clean, "contracts"):
        raise SystemExit("complete suite report was rejected")
    missing = reconcile_rows(expected, clean[:1], "contracts")
    if not any(item["problem"] == "missing" and item["name"] == "beta" for item in missing):
        raise SystemExit("missing suite was accepted")
    unexpected = reconcile_rows(expected, clean + [
        {"kind": "contracts", "name": "gamma", "ok": True, "returncode": 0},
    ], "contracts")
    if not any(item["problem"] == "unexpected" for item in unexpected):
        raise SystemExit("unexpected suite was accepted")
    duplicate = reconcile_rows(expected, clean + [clean[0]], "contracts")
    if not any(item["problem"] == "duplicate" for item in duplicate):
        raise SystemExit("duplicate suite was accepted")
    timed = reconcile_rows(["alpha"], [
        {"kind": "contracts", "name": "alpha", "ok": False, "returncode": -9},
    ], "contracts")
    if not any(item["problem"] == "timed-out" for item in timed):
        raise SystemExit("timed-out suite was accepted")
    incomplete = reconcile_rows(["alpha"], [
        {"kind": "contracts", "name": "alpha", "ok": False, "error": "not started before deadline"},
    ], "contracts")
    if not any(item["problem"] == "incomplete" for item in incomplete):
        raise SystemExit("incomplete suite was accepted")
    incomplete_ok = reconcile_rows(["alpha"], [
        {"kind": "contracts", "name": "alpha", "ok": True},
    ], "contracts")
    if not any(item["problem"] == "incomplete" and item["name"] == "alpha" for item in incomplete_ok):
        raise SystemExit("incomplete success record was accepted")
    sample = _with_environment({"kind": "contracts", "name": "alpha"})
    environment = sample["environment"]
    qualified = environment["qualified_pure_host"]
    if [qualified["pass"], qualified["fail"], qualified["error"], qualified["skip"]] != [1571, 12, 57, 7]:
        raise SystemExit("qualified pure-host reading changed")
    if not isinstance(environment["gaps"], list):
        raise SystemExit("environment gaps missing")
    print("shard_gates self-test ok (%s suites, includes postgame-statics)" % len(names))
    return 0


def _with_environment(row):
    """Record the two host pins whose absence moves pure-host tests to error or skip."""
    if str(PROJECT) not in sys.path:
        sys.path.insert(0, str(PROJECT))
    from tools.shard_gates_report import host_requirements
    row["environment"] = host_requirements(repo=PROJECT)
    return row


def run_shard(kind, name, output, deadline):
    # run.py creates --output itself and refuses an existing directory.
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise SystemExit(f"shard output already exists: {output}")
    if kind == "contracts":
        command = ["contracts " + name]
        timeout, ready, frames = "120", "90", "1800"
    else:
        command = ["catalog " + name]
        timeout, ready, frames = "600", "180", "18000"
    argv = [
        sys.executable, str(PROJECT / "tools/harness/run.py"),
        "--output", str(output),
        "--timeout", timeout,
        "--ready-timeout", ready,
        "--max-frames", frames,
        *command,
    ]
    env = os.environ.copy()
    env["PLAYDATE_SDK_PATH"] = env.get("PLAYDATE_SDK_PATH") or str(Path.home() / "Developer/PlaydateSDK")
    env["PATH"] = str(Path(env["PLAYDATE_SDK_PATH"]) / "bin") + os.pathsep + env.get("PATH", "")
    env["DISPLAY"] = env.get("DISPLAY") or ":99"
    env["PYTHONPATH"] = str(PROJECT) + os.pathsep + env.get("PYTHONPATH", "")
    log = output.parent / (output.name + ".log")
    started = time.time()
    if deadline is not None and started >= deadline:
        row = {"kind": kind, "name": name, "ok": False, "error": "deadline before launch", "output": str(output)}
        return _with_environment(row)
    with log.open("w") as handle:
        process = subprocess.Popen(argv, cwd=PROJECT, stdout=handle, stderr=subprocess.STDOUT, env=env)
        try:
            code = process.wait(timeout=int(timeout) + int(ready) + 60)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            code = -9
    tail = log.read_text(errors="replace")[-2000:]
    row = {
        "kind": kind, "name": name, "returncode": code, "ok": code == 0,
        "seconds": round(time.time() - started, 1), "output": str(output), "tail": tail,
    }
    row = _with_environment(row)
    if code == 0 and kind == "catalog":
        catalog = output / "catalog.json"
        if not catalog.is_file():
            row["ok"] = False
            row["error"] = "catalog.json missing"
        else:
            data = json.loads(catalog.read_text())
            images = data.get("images") or []
            row["images"] = len(images)
            row["missing"] = len(data.get("missing") or [])
            if not images or row["missing"]:
                row["ok"] = False
                row["error"] = "empty catalog or missing assets"
    return row


def png_hashes(root):
    frames = root / "frames"
    hashes = {}
    if not frames.is_dir():
        return hashes
    for path in sorted(frames.glob("*.png")):
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def compare_catalogs(head_root, main_root):
    report = []
    for name in EXPORTERS:
        head = png_hashes(head_root / f"catalog-{name}")
        main = png_hashes(main_root / f"catalog-{name}")
        only_head = sorted(set(head) - set(main))
        only_main = sorted(set(main) - set(head))
        changed = sorted(path for path in set(head) & set(main) if head[path] != main[path])
        report.append({
            "name": name,
            "ok": not only_head and not only_main and not changed and bool(head),
            "head_images": len(head),
            "main_images": len(main),
            "only_head": only_head[:20],
            "only_main": only_main[:20],
            "changed": changed[:20],
            "only_head_count": len(only_head),
            "only_main_count": len(only_main),
            "changed_count": len(changed),
        })
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--deadline-epoch", type=float, default=None)
    parser.add_argument("--skip-contracts", action="store_true")
    parser.add_argument("--skip-catalog", action="store_true")
    parser.add_argument("--compare", type=Path, help="other shard root to compare catalog PNGs against")
    parser.add_argument("--reconcile", type=Path, help="shards.json to check against discovered suites")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.reconcile:
        rows = json.loads(args.reconcile.read_text())
        problems = reconcile_rows(suite_names(), rows, "contracts")
        problems += reconcile_rows(EXPORTERS, rows, "catalog")
        print(json.dumps(problems, indent=2))
        failed = [row for row in rows if not row.get("ok")]
        return 1 if problems or failed else 0
    if args.compare:
        report = compare_catalogs(args.output, args.compare)
        print(json.dumps(report, indent=2))
        return compare_exit(report)
    if args.output is None:
        print("--output is required", file=sys.stderr)
        return 2
    args.output.mkdir(parents=True, exist_ok=True)
    existing = args.output / "shards.json"
    rows = json.loads(existing.read_text()) if existing.is_file() else []
    done = {(row.get("kind"), row.get("name")) for row in rows}
    plan = []
    if not args.skip_catalog:
        plan += [("catalog", name) for name in EXPORTERS]
    if not args.skip_contracts:
        plan += [("contracts", name) for name in suite_names()]
    for index, (kind, name) in enumerate(plan, 1):
        if (kind, name) in done:
            continue
        if args.deadline_epoch is not None and time.time() >= args.deadline_epoch:
            rows.append({"kind": kind, "name": name, "ok": False, "error": "not started before deadline"})
            continue
        print(f"[{index}/{len(plan)}] {kind} {name}", flush=True)
        row = run_shard(kind, name, args.output / f"{kind}-{name}", args.deadline_epoch)
        rows.append(row)
        print(f"{kind} {name}: {'PASS' if row.get('ok') else 'FAIL'} {row.get('seconds', '')}", flush=True)
        (args.output / "shards.json").write_text(json.dumps(rows, indent=2))
    problems = reconcile_rows(suite_names(), rows, "contracts")
    if not args.skip_catalog:
        problems += reconcile_rows(EXPORTERS, rows, "catalog")
    failed = [row for row in rows if not row.get("ok")]
    print(f"done {len(rows) - len(failed)}/{len(rows)} green, {len(failed)} red", flush=True)
    if problems:
        print(json.dumps(problems, indent=2), flush=True)
    return 1 if problems or failed else 0


if __name__ == "__main__":
    sys.exit(main())
