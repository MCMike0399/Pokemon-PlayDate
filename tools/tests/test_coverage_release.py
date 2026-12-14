"""Release CLI fails when a reachable mechanics entry is unimplemented."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "tools/check_coverage_matrix.py"
MATRIX = ROOT / "docs/validation/coverage-current.json"
MECHANICS = ROOT / "docs/validation/inventory-mechanics.json"


class ReleaseCoverageTests(unittest.TestCase):
    def test_release_fails_on_injected_reachable_unimplemented_move(self):
        document = json.loads(MECHANICS.read_text())
        document["entries"].append({
            "key": "injectedUnimplemented",
            "kind": "move",
            "name": "Injected",
            "reachable": True,
            "channels": ["test"],
            "status": {"verdict": "unimplemented", "diffs": [], "uncovered_callbacks": ["onHit"]},
        })
        with tempfile.TemporaryDirectory() as folder:
            injected = Path(folder) / "mechanics.json"
            injected.write_text(json.dumps(document))
            failed = self.run_release(injected)
            baseline = self.run_release(MECHANICS)
        self.assertNotEqual(failed.returncode, 0)
        self.assertTrue(any(
            "reachable_unimplemented" in line and "injectedUnimplemented" in line
            for line in failed.stdout.splitlines()
        ))
        self.assertFalse(any("injectedUnimplemented" in line for line in baseline.stdout.splitlines()))

    def run_release(self, mechanics):
        return subprocess.run(
            [sys.executable, str(CHECKER), "--project", str(ROOT), "--matrix", str(MATRIX), "--release", "--mechanics", str(mechanics)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )


if __name__ == "__main__":
    unittest.main()
