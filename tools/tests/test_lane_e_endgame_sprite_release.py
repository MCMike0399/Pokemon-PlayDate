"""Continuing a departed endgame room must rebuild Lance's sprite.

EndgameStory.prepareArt stores unmapped Elite Four strips under
endgame_ keys. CeruleanContent.releaseDepartedStrips drops the render
cache on the next switchZone and only nils cerulean_ factory slots.
installArt then sees endgame_sprite_lance still installed against an
empty cache and raises source actor art replaced. The title reports
that the save could not be opened.

Sequence 509 in Lance's room failed that way on main 6abf7676:
data/ceruleanContent.lua:303: source actor art replaced
key=endgame_sprite_lance. The change is
tools/notes/lane-e-endgame-sprite-release.patch. This test fails until
that release also drops endgame_ keys.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTENT = ROOT / "Source/data/ceruleanContent.lua"
PATCH = ROOT / "tools/notes/lane-e-endgame-sprite-release.patch"
DROP = 'key:sub(1, 8) == "endgame_"'


class EndgameSpriteReleaseTests(unittest.TestCase):
    def test_patch_drops_endgame_factory_slots(self):
        patch = PATCH.read_text(encoding="utf-8")
        self.assertIn(DROP, patch)
        self.assertIn("CeruleanContent.releaseDepartedStrips", patch)

    def test_departed_strip_release_drops_endgame_sprites(self):
        source = CONTENT.read_text(encoding="utf-8")
        body = source.split("function CeruleanContent.releaseDepartedStrips", 1)[1].split("\nfunction", 1)[0]
        self.assertIn(
            DROP,
            body,
            "Drop endgame_ factory slots with the cerulean_ slots when the "
            "render cache is released. Apply tools/notes/lane-e-endgame-sprite-release.patch",
        )
        self.assertLess(body.index(DROP), body.index("SpriteFactory.npc[key] = nil"))


if __name__ == "__main__":
    unittest.main()
