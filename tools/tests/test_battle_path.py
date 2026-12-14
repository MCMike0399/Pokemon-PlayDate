"""Self-move anchors, hidden damage totals, text-box advance, and SHIFT party."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/battle_path_host.lua'


def lua_binary():
    return host_env.lua_binary()


class BattlePathTests(unittest.TestCase):
    def test_animation_damage_box_and_shift_party(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('battle-path-host ok', completed.stdout)


if __name__ == '__main__':
    unittest.main()
