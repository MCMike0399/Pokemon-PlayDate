"""Shutdown must give the capped launcher time to remove its container."""
import unittest
from pathlib import Path

from tools.harness import run as session


class ShutdownTests(unittest.TestCase):
    def test_shutdown_waits_for_the_container_to_be_removed(self):
        # docker stop and docker rm each allow 20s, and the signal handler
        # stops once before the final removal. SIGKILL sooner leaves the container.
        self.assertGreaterEqual(session.SIMULATOR_SHUTDOWN_SECONDS, 65)
        source = Path(session.__file__).read_text(encoding="utf-8")
        self.assertIn("process.terminate()", source)
        self.assertIn("process.wait(timeout=SIMULATOR_SHUTDOWN_SECONDS)", source)
