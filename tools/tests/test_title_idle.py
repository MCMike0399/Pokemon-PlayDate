"""Blue title idle host check. The Simulator is not required."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/title_idle_host.lua'


def lua_binary():
    return host_env.lua_binary()


class TitleIdleHostTests(unittest.TestCase):
    def test_blue_title_cycle(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('title-idle-host ok', completed.stdout)


if __name__ == '__main__':
    unittest.main()
