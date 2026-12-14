#!/usr/bin/env python3
"""Compare two gate reports by test identity.

A difference is a changed outcome, a new or removed skip, a timeout, a
missing test, or a resource failure. Identical reports print nothing and
exit 0. Any difference prints one JSON object per test and exits 1.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

OUTCOMES = ("pass", "fail", "error", "skip", "timeout", "missing", "resource-failure")


def flatten(report):
    if isinstance(report, list):
        rows = report
    else:
        rows = report.get("tests") or []
    found = {}
    duplicates = []
    for row in rows:
        test_id = row["id"]
        if test_id in found:
            duplicates.append(test_id)
        found[test_id] = row
    if duplicates:
        raise SystemExit("duplicate test id in report: " + ", ".join(duplicates[:8]))
    return found


def load_report(path):
    return flatten(json.loads(Path(path).read_text(encoding="utf-8")))


def _kind(before, after):
    if before is None:
        return "unexpected"
    if after is None:
        return "missing"
    left = before.get("outcome")
    right = after.get("outcome")
    if left == right:
        return None
    if right == "skip" or left == "skip":
        return "skip"
    if right == "timeout" or left == "timeout":
        return "timeout"
    if right == "resource-failure" or left == "resource-failure":
        return "resource-failure"
    return "outcome"


def compare(before, after):
    diffs = []
    for test_id in sorted(set(before) | set(after)):
        left = before.get(test_id)
        right = after.get(test_id)
        kind = _kind(left, right)
        if kind is None:
            continue
        diffs.append({
            "id": test_id,
            "kind": kind,
            "before": None if left is None else left.get("outcome"),
            "after": None if right is None else right.get("outcome"),
        })
    return diffs


def compare_paths(before_path, after_path):
    return compare(load_report(before_path), load_report(after_path))


def self_test():
    base = {
        "tests": [
            {"id": "a", "outcome": "pass"},
            {"id": "b", "outcome": "fail"},
            {"id": "c", "outcome": "skip"},
        ]
    }
    same = compare(flatten(base), flatten(json.loads(json.dumps(base))))
    if same:
        raise SystemExit("baseline-vs-baseline was not empty: " + json.dumps(same))
    planted = json.loads(json.dumps(base))
    planted["tests"][0]["outcome"] = "fail"
    diffs = compare(flatten(base), flatten(planted))
    if not diffs or diffs[0]["id"] != "a" or diffs[0]["kind"] != "outcome":
        raise SystemExit("planted regression was not detected: " + json.dumps(diffs))
    missing = {"tests": [{"id": "b", "outcome": "fail"}, {"id": "c", "outcome": "skip"}]}
    kinds = {row["kind"] for row in compare(flatten(base), flatten(missing))}
    if "missing" not in kinds:
        raise SystemExit("missing test was not detected")
    skipped = json.loads(json.dumps(base))
    skipped["tests"][1]["outcome"] = "skip"
    if compare(flatten(base), flatten(skipped))[0]["kind"] != "skip":
        raise SystemExit("new skip was not detected")
    timed = json.loads(json.dumps(base))
    timed["tests"][0]["outcome"] = "timeout"
    if compare(flatten(base), flatten(timed))[0]["kind"] != "timeout":
        raise SystemExit("timeout was not detected")
    starved = json.loads(json.dumps(base))
    starved["tests"][0]["outcome"] = "resource-failure"
    if compare(flatten(base), flatten(starved))[0]["kind"] != "resource-failure":
        raise SystemExit("resource failure was not detected")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        before = root / "before.json"
        after = root / "after.json"
        before.write_text(json.dumps(base), encoding="utf-8")
        after.write_text(json.dumps(base), encoding="utf-8")
        if compare_paths(before, after):
            raise SystemExit("file baseline-vs-baseline was not empty")
        planted_path = root / "planted.json"
        planted_path.write_text(json.dumps(planted), encoding="utf-8")
        if not compare_paths(before, planted_path):
            raise SystemExit("file planted regression did not fail")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", nargs="?")
    parser.add_argument("after", nargs="?")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        self_test()
        print("gate_compare self-test ok")
        return 0
    if not args.before or not args.after:
        print("pass two report paths, or --self-test", file=sys.stderr)
        return 2
    diffs = compare_paths(args.before, args.after)
    for row in diffs:
        print(json.dumps(row, sort_keys=True))
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
