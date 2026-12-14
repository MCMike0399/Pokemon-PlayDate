"""Hyper Beam, Giga Impact, Thrash, Outrage, and freeze-thaw host checks."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/recharge_rampage_freeze_host.lua'


def lua_binary():
    return host_env.lua_binary()


class RechargeRampageFreezeTests(unittest.TestCase):
    def test_recharge_rampage_and_freeze_thaw(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('recharge-rampage-freeze-host ok', completed.stdout)


if __name__ == '__main__':
    unittest.main()
