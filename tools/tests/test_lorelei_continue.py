"""Continue of the lane-j Lorelei 1337 save.

The saved actor is already on her padded object tile, (6, 2), after the
autowalk. Continue must keep that tile, the party, the PC, and the rest of
the session, and talking to her must still start the fight. An old STAY
delay record publishes as static on that same tile. A static cell off her
script route is refused.
"""
import hashlib
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tools/fixtures/lorelei-1337/adventure.a.json"
HOST = ROOT / "tools/tests/lorelei_continue_host.lua"
DIGEST = "e5d213ac71d7ce9ad42bc4b5990f1e60adbcde2d837ad6c2468a5042ba578396"


class LoreleiContinueTests(unittest.TestCase):
    def test_fixture_is_the_lane_j_save(self):
        data = FIXTURE.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), DIGEST)
        self.assertEqual(len(data), 25971)

    def test_continue_keeps_lorelei_and_starts_her_fight(self):
        completed = subprocess.run(
            ["lua5.4", str(HOST), str(ROOT), str(FIXTURE)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("LORELEI_CONTINUE_OK party=6 money=276 actor=6,2 fight=trainer-battle", completed.stdout)
        self.assertIn(
            "SEMANTIC_CONTINUE_OK party=6 pc=0 moves=6 traits=6 bag=17 money=276 flags=149/168 "
            "world=8 actors=1 rng=64977/7482 learning=0 daycare=0 safari=inactive fossil=0 hall=0 names=BLUE/RED",
            completed.stdout,
        )


if __name__ == "__main__":
    unittest.main()
