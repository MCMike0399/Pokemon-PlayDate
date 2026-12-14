"""Facing past the map edge skips the event lookup. An in-map Name Rater is dispatched."""

import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "tools/tests/name_rater_bounds_host.lua"


def lua_binary():
    override = os.environ.get("LUA")
    if override:
        return override
    for name in ("lua5.4", "lua"):
        found = shutil.which(name)
        if found:
            return found
    raise AssertionError("Lua 5.4 is required")


class NameRaterBoundsTests(unittest.TestCase):
    def test_off_map_event_is_skipped_and_in_map_event_is_dispatched(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn("name-rater-bounds ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
