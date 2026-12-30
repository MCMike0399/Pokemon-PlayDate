"""Observable PC and Pokédex UI behavior."""
import subprocess
import unittest
from pathlib import Path

from tools.tests import _env as host_env

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "tools" / "tests" / "pc_dex_ui_host.lua"


class PcDexUiTests(unittest.TestCase):
    def run_mode(self, mode):
        completed = subprocess.run(
            [host_env.lua_binary(), str(HOST), str(ROOT), mode],
            check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn("pc-dex-ui " + mode + " ok", completed.stdout)

    def test_oak_rates_owned_pokemon_without_changing_the_dex(self):
        self.run_mode("oak")

    def test_rating_bands_and_storage_sentences_match_the_source_text(self):
        self.run_mode("bands")

    def test_bill_pc_uses_the_met_flag_and_storage_sentences(self):
        self.run_mode("bill")

    def test_item_pc_uses_the_storage_sentences(self):
        self.run_mode("item")

    def test_dex_list_pages_by_seven_and_opens_the_side_menu(self):
        self.run_mode("dex")


if __name__ == "__main__":
    unittest.main()
