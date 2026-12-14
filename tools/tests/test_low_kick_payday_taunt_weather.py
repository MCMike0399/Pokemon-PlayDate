"""Low Kick, Pay Day, Taunt, Sunny Day, and Hail host checks."""
from tools.tests import _env as host_env
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / 'tools/tests/low_kick_payday_taunt_weather_host.lua'


def lua_binary():
    return host_env.lua_binary()


class LowKickPayDayTauntWeatherTests(unittest.TestCase):
    def test_weight_coins_taunt_and_weather(self):
        completed = subprocess.run(
            [lua_binary(), str(HOST), str(ROOT)],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn('low-kick-payday-taunt-weather-host ok', completed.stdout)


if __name__ == '__main__':
    unittest.main()
