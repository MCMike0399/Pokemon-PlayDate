"""The Cerulean owner pin still names the pre-release content file.

b0af0e32 and 25609a6d changed Source/data/ceruleanContent.lua. The
committed projection in Source/dev/ceruleanJourney.json still hashes
the previous bytes, so a continue that binds the Kanto route stops
with "Cerulean owner projection has stale source: data/ceruleanContent.lua".
Regenerate with tools/generate_cerulean_journey.py. The change is
tools/notes/lane-e-cerulean-content-pin.patch. This test fails until
that pin matches the file.
"""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = ROOT / "Source/dev/ceruleanJourney.json"
CONTENT = ROOT / "Source/data/ceruleanContent.lua"
PATCH = ROOT / "tools/notes/lane-e-cerulean-content-pin.patch"


class CeruleanContentPinTests(unittest.TestCase):
    def test_patch_refreshes_the_content_hash(self):
        patch = PATCH.read_text(encoding="utf-8")
        digest = hashlib.sha256(CONTENT.read_bytes()).hexdigest()
        self.assertIn(digest, patch)
        self.assertIn("data/ceruleanContent.lua", patch)

    def test_committed_pin_matches_cerulean_content(self):
        pinned = json.loads(PIN.read_text(encoding="utf-8"))["sources"]["data/ceruleanContent.lua"]
        actual = hashlib.sha256(CONTENT.read_bytes()).hexdigest()
        self.assertEqual(
            pinned,
            actual,
            "Regenerate Source/dev/ceruleanJourney.json. "
            "Apply tools/notes/lane-e-cerulean-content-pin.patch",
        )


if __name__ == "__main__":
    unittest.main()
