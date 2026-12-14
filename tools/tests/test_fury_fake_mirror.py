"""Gen V Fury Cutter, Fake Out, and Mirror Move host checks. The Simulator is not required."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/fury_fake_mirror_host.lua'


def lua_binary():
    return host_env.lua_binary()


class FuryFakeMirrorHostTests(unittest.TestCase):
    def test_fury_cutter_fake_out_and_mirror_move(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('fury-fake-mirror-host ok', completed.stdout)


if __name__ == '__main__':
    unittest.main()
