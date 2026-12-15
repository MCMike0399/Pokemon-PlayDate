#!/usr/bin/env python3
"""Run tools/tests by class, and check that every test has one class.

Classes are pure-host, sdk-compile, simulator, and device. The committed
map is tools/test_classes.json. --check-classes rebuilds that map from the
tree and fails if a test is missing, duplicated, or labeled with anything
other than one of those four classes.
"""
import argparse
import ast
import json
import os
import subprocess
import sys
import time
import traceback
import unittest
from pathlib import Path

CLASSES = ("pure-host", "sdk-compile", "simulator", "device")
RANK = {name: index for index, name in enumerate(CLASSES)}
PROJECT = Path(__file__).resolve().parents[1]
CLASSES_PATH = PROJECT / "tools/test_classes.json"

SIMULATOR_TEXT = (
    "PlaydateSimulator",
    "tools/harness/run.py",
    "tools/harness/suite.py",
    "shard_gates.py",
)
COMPILE_TEXT = ("bin/pdc", "--build-only")
DEVICE_TEXT = ("pdutil", "datadisk")
SUBPROCESS_FUNCS = {"run", "Popen", "check_call", "check_output", "call"}
RESOURCE_MARKERS = (
    "not installed",
    "sdk not found",
    "playdate sdk",
    "no space left",
    "cannot allocate",
    "resource temporarily unavailable",
    "mallocpool",
    "display is unset",
)


def _is_subprocess_call(node):
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr not in SUBPROCESS_FUNCS:
        return False
    value = func.value
    if isinstance(value, ast.Name) and value.id == "subprocess":
        return True
    return isinstance(value, ast.Attribute) and value.attr == "subprocess"


def _call_text(node):
    parts = []
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            parts.append(child.value)
    return " ".join(parts)


def _module_names(tree):
    names = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        text = _call_text(node)
        for target in node.targets:
            if isinstance(target, ast.Name):
                names[target.id] = text
    return names


def direct_rank(func_node, module_names=None):
    module_names = module_names or {}
    rank = 0
    calls = [node for node in ast.walk(func_node) if isinstance(node, ast.Call)]
    mentions_patch = any(
        isinstance(node, ast.Name) and node.id == "patch"
        or isinstance(node, ast.Attribute) and node.attr == "patch"
        for node in ast.walk(func_node)
    )
    for node in calls:
        func = node.func
        if mentions_patch:
            continue
        if isinstance(func, ast.Attribute) and func.attr == "prepare":
            owner = func.value
            owner_name = owner.id if isinstance(owner, ast.Name) else ""
            if "build" in owner_name.lower() or owner_name in {"run", "smoke", "build_smoke"}:
                rank = max(rank, RANK["sdk-compile"])
        if isinstance(func, ast.Name) and func.id == "prepare":
            rank = max(rank, RANK["sdk-compile"])
    subprocess_calls = [node for node in calls if _is_subprocess_call(node)]
    if not subprocess_calls:
        return rank
    texts = [_call_text(func_node)]
    for node in ast.walk(func_node):
        if isinstance(node, ast.Name) and node.id in module_names:
            texts.append(module_names[node.id])
        if isinstance(node, ast.Constant) and node.value == "simulator":
            texts.append("PlaydateSimulator")
    blob = " ".join(texts)
    lowered = blob.lower()
    if any(marker in lowered for marker in DEVICE_TEXT):
        rank = max(rank, RANK["device"])
    if any(marker in blob for marker in SIMULATOR_TEXT):
        build_only = "--build-only" in blob and "PlaydateSimulator" not in blob and "tools/harness/run.py" not in blob
        if build_only:
            rank = max(rank, RANK["sdk-compile"])
        else:
            rank = max(rank, RANK["simulator"])
    elif any(marker in blob for marker in COMPILE_TEXT):
        rank = max(rank, RANK["sdk-compile"])
    return rank


def _bases_unittest(class_node, class_nodes):
    seen = set()

    def walk(node):
        if node in seen:
            return False
        seen.add(node)
        for base in node.bases:
            if isinstance(base, ast.Name) and base.id == "TestCase":
                return True
            if isinstance(base, ast.Attribute) and base.attr == "TestCase":
                return True
            if isinstance(base, ast.Name) and base.id in class_nodes:
                if walk(class_nodes[base.id]):
                    return True
        return False

    return walk(class_node)


def _callee_names(func_node):
    names = set()
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            names.add(func.id)
        elif isinstance(func, ast.Attribute):
            names.add(func.attr)
    return names


def classify_tree(project=None):
    """Return {test id: class} for every TestCase method in tools/tests."""
    project = Path(project or PROJECT)
    root = project / "tools/tests"
    classes = {}
    for path in sorted(root.glob("test_*.py")):
        module = "tools.tests." + path.stem
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        functions = {}
        class_nodes = {}
        module_names = _module_names(tree)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                class_nodes[node.name] = node
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        functions[node.name + "." + item.name] = item
        ranks = {name: direct_rank(node, module_names) for name, node in functions.items()}
        changed = True
        while changed:
            changed = False
            for name, node in functions.items():
                best = ranks[name]
                for callee in _callee_names(node):
                    if callee in functions:
                        best = max(best, ranks[callee])
                    for class_name in class_nodes:
                        key = class_name + "." + callee
                        if key in ranks:
                            best = max(best, ranks[key])
                if best != ranks[name]:
                    ranks[name] = best
                    changed = True
        for class_name, class_node in class_nodes.items():
            if not _bases_unittest(class_node, class_nodes):
                continue
            setup = 0
            for hook in ("setUp", "setUpClass", "tearDown", "tearDownClass"):
                key = class_name + "." + hook
                setup = max(setup, ranks.get(key, 0))
            for item in class_node.body:
                if not isinstance(item, ast.FunctionDef) or not item.name.startswith("test"):
                    continue
                key = class_name + "." + item.name
                test_id = module + "." + class_name + "." + item.name
                if test_id in classes:
                    raise SystemExit("duplicate test id " + test_id)
                classes[test_id] = CLASSES[max(ranks.get(key, 0), setup)]
    return classes


def unittest_ids(project=None):
    import importlib
    project = Path(project or PROJECT)
    sys.path.insert(0, str(project))
    loader = unittest.defaultTestLoader
    ids = []
    failed = []

    def walk(node):
        if isinstance(node, unittest.TestSuite):
            for child in node:
                walk(child)
        else:
            ids.append(node.id())

    for path in sorted((project / "tools/tests").glob("test_*.py")):
        name = "tools.tests." + path.stem
        try:
            module = importlib.import_module(name)
        except Exception as error:
            failed.append(name + ": " + type(error).__name__ + ": " + str(error).splitlines()[0][:200])
            continue
        walk(loader.loadTestsFromModule(module))
    return ids, failed


def check_classes(project=None, path=None):
    project = Path(project or PROJECT)
    path = Path(path or (project / "tools/test_classes.json"))
    fresh = classify_tree(project)
    problems = []
    if len(fresh) != len(set(fresh)):
        problems.append("classifier emitted a duplicate id")
    for test_id, label in fresh.items():
        if label not in CLASSES:
            problems.append(test_id + " has class " + label)
    if not path.is_file():
        problems.append("missing " + str(path))
        return problems, fresh, []
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved_tests = saved.get("tests") or {}
    if set(saved_tests) != set(fresh):
        missing = sorted(set(fresh) - set(saved_tests))
        extra = sorted(set(saved_tests) - set(fresh))
        if missing:
            problems.append("missing from map: " + ", ".join(missing[:8]))
        if extra:
            problems.append("unexpected in map: " + ", ".join(extra[:8]))
    for test_id, label in saved_tests.items():
        if label not in CLASSES:
            problems.append(test_id + " has class " + str(label))
        elif test_id in fresh and fresh[test_id] != label:
            problems.append(test_id + " map " + label + " classifier " + fresh[test_id])
    loaded, failed = unittest_ids(project)
    if len(loaded) != len(set(loaded)):
        problems.append("unittest discovery returned a duplicate id")
    unexpected = sorted(set(loaded) - set(fresh))
    if unexpected:
        problems.append("unittest id missing from classifier: " + ", ".join(unexpected[:8]))
    failed_modules = {item.split(":", 1)[0] for item in failed}
    for name in sorted(failed_modules):
        prefix = name + "."
        if not any(test_id.startswith(prefix) for test_id in fresh):
            problems.append(name + " did not import and has no classified tests")
    return problems, fresh, failed


def write_classes(project=None, path=None):
    project = Path(project or PROJECT)
    path = Path(path or (project / "tools/test_classes.json"))
    fresh = classify_tree(project)
    counts = {name: 0 for name in CLASSES}
    for label in fresh.values():
        counts[label] += 1
    payload = {
        "version": 1,
        "classes": list(CLASSES),
        "counts": counts,
        "tests": dict(sorted(fresh.items())),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def load_classes(project=None, path=None):
    project = Path(project or PROJECT)
    path = Path(path or (project / "tools/test_classes.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    tests = data.get("tests") or {}
    return tests


def _outcome_from_exc(err):
    if err is None or isinstance(err[1], AssertionError):
        return None
    text = str(err[1])
    lowered = text.lower()
    if any(marker in lowered for marker in RESOURCE_MARKERS):
        return "resource-failure", text.splitlines()[0][:300] if text else ""
    return None


class RecordingResult(unittest.TextTestResult):
    def __init__(self, record, stream, descriptions, verbosity):
        super().__init__(stream, descriptions, verbosity)
        self.record = record
        self._started = {}

    def startTest(self, test):
        self._started[test.id()] = time.time()
        super().startTest(test)

    def _write(self, test, outcome, detail=""):
        started = self._started.get(test.id(), time.time())
        row = {
            "id": test.id(),
            "outcome": outcome,
            "seconds": round(time.time() - started, 3),
            "detail": _exc_detail(detail),
        }
        with open(self.record, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")

    def addSuccess(self, test):
        super().addSuccess(test)
        self._write(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        special = _outcome_from_exc(err)
        detail = "".join(traceback.format_exception(*err))
        if special:
            self._write(test, special[0], detail)
        else:
            self._write(test, "fail", detail)

    def addError(self, test, err):
        super().addError(test, err)
        special = _outcome_from_exc(err)
        detail = "".join(traceback.format_exception(*err))
        if special:
            self._write(test, special[0], detail)
        else:
            self._write(test, "error", detail)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._write(test, "skip", str(reason))

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._write(test, "fail", "expected failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._write(test, "fail", "unexpected success")


def worker_main(project, record, ids):
    sys.path.insert(0, str(project))
    suite = unittest.defaultTestLoader.loadTestsFromNames(ids)
    result = RecordingResult(record, sys.stderr, False, 1)
    suite.run(result)
    return 0 if result.wasSuccessful() else 1


def _exc_detail(detail):
    text = detail or ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    for line in reversed(lines):
        if line.startswith((
            "ModuleNotFoundError", "ImportError", "FileNotFoundError",
            "AssertionError", "OSError", "RuntimeError", "SystemExit",
            "ValueError", "IndexError",
        )) or line.endswith("Error") or "Error:" in line:
            return line[:300]
    return lines[-1][:300]


def _inherit_setup(test_id, setup_rows):
    """A class or module fixture error is the outcome of every test it blocked."""
    for row in setup_rows:
        raw = row["id"]
        if raw.startswith("setUpClass ("):
            qual = raw[len("setUpClass ("):-1]
            if test_id.startswith(qual + "."):
                return {**row, "id": test_id}
        elif raw.startswith("setUpModule ("):
            qual = raw[len("setUpModule ("):-1]
            if test_id.startswith(qual + "."):
                return {**row, "id": test_id}
        elif raw.startswith("unittest.loader._FailedTest."):
            suffix = raw.rsplit(".", 1)[-1]
            if ("." + suffix + ".") in test_id:
                return {**row, "id": test_id}
    return None


def run_class(label, project, classes, report_path, module_timeout):
    project = Path(project)
    selected = [test_id for test_id, test_class in sorted(classes.items()) if test_class == label]
    by_module = {}
    for test_id in selected:
        module = test_id.rsplit(".", 2)[0]
        by_module.setdefault(module, []).append(test_id)
    rows = []
    report_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(project) + os.pathsep + env.get("PYTHONPATH", "")
    for module, ids in by_module.items():
        record = report_path.with_suffix(".jsonl")
        if record.exists():
            record.unlink()
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--project",
            str(project),
            "--worker",
            module,
            "--record",
            str(record),
            "--",
            *ids,
        ]
        started = time.time()
        process = subprocess.Popen(
            command, cwd=str(project), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        timed_out = False
        stdout = stderr = ""
        try:
            stdout, stderr = process.communicate(timeout=module_timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            stdout, stderr = process.communicate()
        finished = {}
        setup_rows = []
        if record.is_file():
            for line in record.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                row["class"] = label
                if row["id"].startswith(("setUpClass (", "setUpModule (", "unittest.loader._FailedTest.")):
                    setup_rows.append(row)
                else:
                    finished[row["id"]] = row
            record.unlink()
        for test_id in ids:
            if test_id in finished:
                rows.append(finished[test_id])
                continue
            inherited = _inherit_setup(test_id, setup_rows)
            if inherited is not None:
                rows.append(inherited)
                continue
            detail = "module timed out" if timed_out else "module exited before this test was recorded"
            tail = (stderr or stdout or "").strip().splitlines()
            if tail:
                detail = tail[-1][:300]
            rows.append({
                "id": test_id,
                "class": label,
                "outcome": "timeout" if timed_out else "error",
                "seconds": round(time.time() - started, 3),
                "detail": detail,
            })
        _write_report(report_path, label, rows)
        print(json.dumps({
            "module": module,
            "done": len(rows),
            "selected": len(selected),
        }, sort_keys=True), flush=True)
    return rows


def _write_report(report_path, label, rows):
    report_path.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    for row in rows:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    payload = {"class": label, "counts": counts, "tests": rows}
    report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--class", dest="label", choices=CLASSES)
    parser.add_argument("--project", type=Path, default=PROJECT)
    parser.add_argument("--classes", type=Path, default=None)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--write-classes", action="store_true")
    parser.add_argument("--check-classes", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--module-timeout", type=float, default=600)
    parser.add_argument("--worker", default=None)
    parser.add_argument("--record", default=None)
    parser.add_argument("ids", nargs="*")
    args = parser.parse_args(argv)
    if args.worker:
        if not args.record or not args.ids:
            print("worker needs --record and test ids", file=sys.stderr)
            return 2
        return worker_main(args.project, args.record, args.ids)
    project = args.project
    class_path = args.classes or (project / "tools/test_classes.json")
    if args.write_classes:
        payload = write_classes(project, class_path)
        print(json.dumps(payload["counts"], sort_keys=True))
        return 0
    if args.check_classes:
        problems, fresh, failed = check_classes(project, class_path)
        counts = {name: 0 for name in CLASSES}
        for label in fresh.values():
            counts[label] += 1
        print(json.dumps({
            "tests": len(fresh),
            "counts": counts,
            "problems": problems,
            "import_failures": failed,
        }, indent=2))
        return 1 if problems else 0
    classes = load_classes(project, class_path)
    if args.list:
        for test_id, label in sorted(classes.items()):
            if args.label is None or label == args.label:
                print(label + "\t" + test_id)
        return 0
    if not args.label:
        print("pass --class, --write-classes, or --check-classes", file=sys.stderr)
        return 2
    if not args.report:
        print("--report is required when running a class", file=sys.stderr)
        return 2
    rows = run_class(args.label, project, classes, args.report, args.module_timeout)
    counts = {}
    for row in rows:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    payload = {
        "class": args.label,
        "counts": counts,
        "tests": rows,
    }
    args.report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"class": args.label, "counts": counts}, sort_keys=True))
    bad = [name for name in ("fail", "error", "skip", "timeout", "resource-failure") if counts.get(name)]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
