"""Gen V effects for the endgame roster abilities that had no callback."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/endgame_ability_host.lua'


def lua_binary():
    return host_env.lua_binary()


class EndgameAbilityTests(unittest.TestCase):
    def test_roster_abilities_do_their_gen5_effect_or_fail_out_loud(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(
            completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('endgame-ability-host ok', completed.stdout)


if __name__ == '__main__':
    unittest.main()
