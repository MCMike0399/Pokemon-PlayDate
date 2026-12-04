#!/usr/bin/env python3
"""The Hall of Fame mon slides in without a partial slice.

pret/pokered af519899 engine/movie/hall_of_fame.asm HoFShowMonOrPlayer:

- The pic tiles stay at hlcoord 12, 5 (map pixel 96, 40). HoFLoadMonPlayerPicTileIDs
  uses TILEMAP_MON_PIC, the 7 by 7 MonTiles list, so the pic is 56px.
- DelayFrame shows the current hSCX, then the step is added. The target
  value is the hold and is not a scroll frame.
- Back: hSCX $c0, step +4, until $a0, hSCY stays $d0. "scroll back pic left".
  The pic enters from the right. The first visible frame shows the left
  edge of the pic.
- Front: hSCY is cleared, hSCX continues from $a0, step -4, until 0.
  "scroll front pic right". The first frame (hSCX $a0) is off the right.

hallPicOrigin wraps a coordinate that is past the right edge back onto the
left whenever any of the 56px would show. On the front scroll that draws
the trailing edge of the pic on the left of the LCD while the previous
frame was fully off the right. Those frames are partial slices. This test
is red on that tree. It does not skip.
"""

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POKERED = Path(os.environ.get("POKERED_REFERENCE_DIR") or os.environ.get("POKERED") or "/tmp/pokemon-host/pokered")
ASM = POKERED / "engine/movie/hall_of_fame.asm"
PIC = 56
SCREEN = 160

PROBE = r"""
function import() end
json = {decodeFile = function() return {} end}
playdate = {graphics = {}}
dofile("Source/game/titleIdle.lua")
dofile("Source/game/endgameStory.lua")
for _, which in ipairs({"back", "front"}) do
    local count = EndgameStory.hallScrollFrames(which)
    for index = 1, count do
        local frame = EndgameStory.hallScrollFrame(which, index)
        io.write(string.format("FRAME %s %d %d %d %d %d\n",
            which, index, frame.scx, frame.scy, frame.x, frame.y))
    end
end
"""


def lua_bin():
    chosen = os.environ.get("LUA")
    if chosen:
        return chosen
    for candidate in ("/tmp/lua54/bin/lua5.4", "/tmp/lua54/bin/lua", "/tmp/lua-5.4.7/src/lua"):
        if os.path.isfile(candidate):
            return candidate
    raise RuntimeError("lua 5.4 is not installed")


def fragment(x):
    """On-screen source interval of the 56px pic, or None when it is fully off."""
    left = max(0, x)
    right = min(SCREEN, x + PIC)
    if right <= left:
        return None
    return (left - x, right - x)


class HallSlideTests(unittest.TestCase):
    def test_slide_in_has_no_partial_slice(self):
        if not ASM.is_file():
            raise RuntimeError(f"pokered hall of fame source missing: {ASM}")
        lines = ASM.read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines[96].startswith("HoFShowMonOrPlayer"))
        self.assertIn("$d0", lines[98])
        self.assertIn("$c0", lines[100])
        self.assertEqual(lines[114].strip(), "hlcoord 12, 5")
        self.assertIn("scroll back pic left", lines[133])
        self.assertIn("scroll front pic right", lines[140])
        self.assertEqual(lines[205].strip(), "hlcoord 12, 5")

        completed = subprocess.run(
            [lua_bin(), "-e", PROBE], cwd=ROOT, check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        frames = {"back": [], "front": []}
        for line in completed.stdout.splitlines():
            if not line.startswith("FRAME "):
                continue
            which, index, scx, scy, x, y = line.split()[1:]
            frames[which].append({
                "index": int(index), "scx": int(scx), "scy": int(scy),
                "x": int(x), "y": int(y),
            })
        self.assertEqual(len(frames["back"]), 56)
        self.assertEqual(len(frames["front"]), 40)
        self.assertEqual(frames["back"][0]["scx"], 0xC0)
        self.assertEqual(frames["back"][0]["scy"], 0xD0)
        self.assertGreaterEqual(frames["back"][0]["x"], SCREEN)
        self.assertEqual(frames["front"][0]["scx"], 0xA0)
        self.assertEqual(frames["front"][0]["scy"], 0)
        self.assertGreaterEqual(frames["front"][0]["x"], SCREEN)

        entered = next(frame for frame in frames["back"] if fragment(frame["x"]))
        seen = fragment(entered["x"])
        self.assertEqual(seen, (0, 4), "the back pic's first visible frame is its left edge entering from the right")
        self.assertEqual(entered["x"], 156)

        slices = []
        for which, group in frames.items():
            previous = None
            pending = False
            for frame in group:
                seen = fragment(frame["x"])
                width = 0 if seen is None else seen[1] - seen[0]
                sliced = seen is not None and width < PIC and seen[0] > 0 and (previous is None or pending)
                if sliced:
                    pending = True
                    slices.append(
                        f"{which}[{frame['index']}] hSCX ${frame['scx']:02x} "
                        f"origin {frame['x']} shows pic pixels {seen[0]}..{seen[1]}")
                elif seen is not None and width == PIC:
                    pending = False
                previous = seen
        self.assertEqual(slices, [], "partially sliced slide frames:\n" + "\n".join(slices))


if __name__ == "__main__":
    unittest.main()
