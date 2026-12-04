#!/usr/bin/env python3
"""Continue rebuilds Pallet and CeruleanContent.installArt asserts.

Main 6abf7676 releases departed strips by clearing CeruleanContent's
rendered cache and deleting only cerulean_ keys. EndgameStory.prepareArt
sends unmapped actors, including Pallet's SPRITE_OAK, through that same
install under endgame_ keys. The next zone build still finds
SpriteFactory.npc.endgame_sprite_oak, the cache entry is gone, and
installArt raises "source actor art replaced". Title continue of the
sequence 513 save stops on "The save could not be opened."

The handoff is tools/notes/lane-e-departed-sprite-release.patch. It is
not applied here. This test fails on the current tree. MallocPoolSize
stays 16645684. No skip.
"""

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROBE = r"""
function import() end
SpriteFactory = {
    npc = {},
    makeSprite = function() return {image = true} end,
    flipped = function(image) return {flipped = image} end,
}
local protectedOak = {who = "oak"}
local protectedRival = {who = "rival"}
SpriteFactory.npc.oak = protectedOak
SpriteFactory.npc.rival = protectedRival
dofile(__SOURCE__)
function CeruleanContent.key(source)
    if source == "SPRITE_BLUE" then return "cerulean_sprite_blue" end
    return "endgame_" .. source:lower()
end
function CeruleanContent.sprite()
    return {standing = {down = 0, up = 1, left = 2}, walking = {down = 0, up = 1, left = 2}}
end
function CeruleanContent.poseImage()
    return {pose = true}
end
local definition = {
    source_revision = "af519899719f0754965776faac0e836a3b906e6d",
    events = {objects = {{sprite = "SPRITE_OAK"}, {sprite = "SPRITE_BLUE"}}},
}
CeruleanContent.installArt(definition)
assert(SpriteFactory.npc.endgame_sprite_oak ~= nil, "oak art was not installed")
assert(SpriteFactory.npc.cerulean_sprite_blue ~= nil, "blue art was not installed")
assert(SpriteFactory.npc.oak == protectedOak, "protected oak was replaced")
assert(SpriteFactory.npc.rival == protectedRival, "protected rival was replaced")
CeruleanContent.releaseDepartedStrips()
assert(SpriteFactory.npc.oak == protectedOak, "release dropped protected oak")
assert(SpriteFactory.npc.rival == protectedRival, "release dropped protected rival")
local ok, err = pcall(CeruleanContent.installArt, definition)
if not ok then
    io.stderr:write(tostring(err) .. "\n")
    os.exit(1)
end
assert(SpriteFactory.npc.endgame_sprite_oak ~= nil, "oak art was not rebuilt")
assert(SpriteFactory.npc.cerulean_sprite_blue ~= nil, "blue art was not rebuilt")
assert(SpriteFactory.npc.oak == protectedOak, "rebuild replaced protected oak")
assert(SpriteFactory.npc.rival == protectedRival, "rebuild replaced protected rival")
print("departed-sprites-reinstalled")
"""


class DepartedSpriteReleaseTests(unittest.TestCase):
    def test_reinstall_after_release_keeps_endgame_oak(self):
        script = ROOT / "Source/data/ceruleanContent.lua"
        code = PROBE.replace("__SOURCE__", json.dumps(str(script)))
        result = subprocess.run(
            ["lua5.4", "-e", code],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertIn("departed-sprites-reinstalled", result.stdout)


if __name__ == "__main__":
    unittest.main()
