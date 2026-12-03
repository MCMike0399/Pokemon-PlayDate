"""Save prompt YES/NO must not cover TIME.

pret/pokered af519899. SaveMenu farcalls PrintSaveScreenText. There is
no DisplaySaveInfo symbol. The info box is hlcoord 4, 0 with b = 8 and
c = $e, so the frame is columns 4-19 and rows 0-9. SaveScreenInfoText
is placed at hlcoord 5, 2 and <NEXT> is two rows:

    PLAYER   row 2
    BADGES   row 4
    #DEX     row 6
    TIME     row 8

Values: wPlayerName at 12, 2; PrintNumBadges at 17, 4;
PrintNumOwnedMons at 16, 6; PrintPlayTime at 13, 8.

SaveTheGame_YesOrNo then uses hlcoord 0, 7 and lb bc, 8, 1. The YES/NO
menu is two_option_menu 4, 3, FALSE. TextBoxBorder's right edge is one
tile past the inner width, so that box is columns 0-5 and rows 7-11.
Column 5 row 8 is the T. The live save screen draws that box, so the
prompt reads IME.

home/yes_no.asm InitYesNoTextBoxParameters is a different menu,
hlcoord 14, 7. Its 6 by 5 frame also crosses the info box (columns
14-19, rows 7-9). tools/notes/lane-e-yes-no-box.patch draws that menu
from BattleMenu and does not change this prompt, so it does not clear
the T. This note only edits Source/game/saveScreen.lua and applies
after that patch.

The save frame keeps column 0, the 4 by 3 size, cursor column 1, and
the YES/NO row offsets. Its top row is below the info box, so the two
frames do not share a tile and TIME is all four letters. The question
lines move with it so the frame does not cover them.

Landing the note edits Source/. E must regenerate
docs/validation/coverage-current.json. test_coverage_matrix compares
the Source fingerprint to snapshot.source_sha256. MallocPoolSize stays
16645684. No skip.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAVE = ROOT / "Source/game/saveScreen.lua"
NOTE = ROOT / "tools/notes/lane-e-save-yes-no-layout.patch"
POKERED = Path("/tmp/pokered")


def function_body(text, name):
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.startswith(name + ":") or line.startswith(name + "::"):
            start = index + 1
            break
    if start is None:
        raise AssertionError(f"missing {name}")
    body = []
    for line in lines[start:]:
        if line and not line[0].isspace() and not line.startswith(";") and not line.startswith("."):
            break
        body.append(line)
    return body


def hlcoords(body):
    found = []
    for line in body:
        stripped = line.strip()
        if stripped.startswith("hlcoord "):
            col, row = stripped.split("hlcoord ", 1)[1].split(";")[0].split(",")
            found.append((int(col.strip().replace("$", "0x"), 0), int(row.strip().replace("$", "0x"), 0)))
    return found


def immediate(line):
    token = line.split(";", 1)[0].split(",", 1)[1].strip().split()[0].replace("$", "0x")
    return int(token, 0)


def outer(col, row, inner_w, inner_h):
    """TextBoxBorder draws the right and bottom edges one tile past the inner run."""
    return (col, row, col + inner_w + 1, row + inner_h + 1)


def overlaps(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def tiles(text, col, row):
    return [(col + offset, row) for offset in range(len(text))]


def split_args(text):
    args, current, depth, quote = [], [], 0, None
    for index, char in enumerate(text):
        if quote:
            current.append(char)
            if char == quote and text[index - 1] != "\\":
                quote = None
            continue
        if char in "\"'":
            quote = char
            current.append(char)
        elif char == "(":
            depth += 1
            current.append(char)
        elif char == ")":
            if depth == 0:
                break
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            args.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    args.append("".join(current).strip())
    return args


def calls(body, name):
    found, cursor = [], 0
    needle = name + "("
    while True:
        start = body.find(needle, cursor)
        if start < 0:
            return found
        found.append(split_args(body[start + len(needle):]))
        cursor = start + len(needle)
    return found


def literal(token):
    token = token.strip()
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
        return token[1:-1]
    return None


def pokered_layout():
    menu = (POKERED / "engine/menus/main_menu.asm").read_text()
    save = (POKERED / "engine/menus/save.asm").read_text()
    strings = (POKERED / "data/yes_no_menu_strings.asm").read_text()
    yes_no = (POKERED / "home/yes_no.asm").read_text()
    info = function_body(menu, "PrintSaveScreenText")
    coords = hlcoords(info)
    width = height = None
    for line in info:
        stripped = line.strip()
        if stripped.startswith("ld b,"):
            height = immediate(stripped)
        elif stripped.startswith("ld c,") and width is None:
            width = immediate(stripped)
        if height is not None and width is not None:
            break
    labels = function_body(menu, "SaveScreenInfoText")
    words = []
    for line in labels:
        if '"' in line:
            words.append(line.split('"', 2)[1])
    confirm = function_body(save, "SaveTheGame_YesOrNo")
    origin = hlcoords(confirm)[0]
    cursor = None
    for line in confirm:
        stripped = line.strip()
        if stripped.startswith("lb bc,"):
            parts = stripped.split("lb bc,", 1)[1].split(";")[0].split(",")
            cursor = (int(parts[1].strip(), 0), int(parts[0].strip(), 0))
    menu_line = next(line for line in strings.splitlines() if line.strip().startswith("two_option_menu "))
    pieces = menu_line.split("two_option_menu ", 1)[1].split(",")
    generic = hlcoords(function_body(yes_no, "InitYesNoTextBoxParameters"))[0]
    return {
        "info_origin": coords[0],
        "info_inner": (width, height),
        "info_outer": outer(coords[0][0], coords[0][1], width, height),
        "labels": [(5, 2 + index * 2, words[index].strip()) for index in range(4)],
        "name": coords[2],
        "badges": coords[3],
        "dex": coords[4],
        "time_value": coords[5],
        "yes_origin": origin,
        "cursor": cursor,
        "yes_inner": (int(pieces[0].strip(), 0), int(pieces[1].strip(), 0)),
        "yes_blank": pieces[2].strip() == "TRUE",
        "generic_origin": generic,
    }


def port_draw():
    source = SAVE.read_text()
    body = source.split("function SaveScreen.draw", 1)[1].split("\nfunction ", 1)[0]
    boxes = []
    for args in calls(body, "TitleIdle.textBox"):
        boxes.append(tuple(int(arg) for arg in args))
    strings = []
    for args in calls(body, "saveFitString"):
        strings.append((literal(args[0]), args[0], int(args[1]), int(args[2])))
    cursor = calls(body, "saveFitChar")[0]
    return body, boxes, strings, int(cursor[1])


class SaveYesNoLayoutTests(unittest.TestCase):
    def test_pokered_save_yes_no_covers_time_and_k_box_does_too(self):
        layout = pokered_layout()
        self.assertEqual(layout["info_origin"], (4, 0))
        self.assertEqual(layout["info_inner"], (14, 8))
        self.assertEqual(layout["info_outer"], (4, 0, 19, 9))
        self.assertEqual(
            [(col, row) for col, row, _word in layout["labels"]],
            [(5, 2), (5, 4), (5, 6), (5, 8)],
        )
        self.assertTrue(layout["labels"][3][2].startswith("TIME"))
        self.assertEqual(layout["name"], (12, 2))
        self.assertEqual(layout["badges"], (17, 4))
        self.assertEqual(layout["dex"], (16, 6))
        self.assertEqual(layout["time_value"], (13, 8))
        self.assertEqual(layout["yes_origin"], (0, 7))
        self.assertEqual(layout["cursor"], (1, 8))
        self.assertEqual(layout["yes_inner"], (4, 3))
        self.assertFalse(layout["yes_blank"])
        yes = outer(0, 7, 4, 3)
        self.assertEqual(yes, (0, 7, 5, 11))
        self.assertTrue(overlaps(layout["info_outer"], yes))
        self.assertIn((5, 8), tiles("TIME", 5, 8))
        self.assertTrue(any(tile[0] <= yes[2] and tile[1] <= yes[3] and tile[0] >= yes[0] and tile[1] >= yes[1] for tile in tiles("TIME", 5, 8)))
        generic = outer(layout["generic_origin"][0], layout["generic_origin"][1], 4, 3)
        self.assertEqual(layout["generic_origin"], (14, 7))
        self.assertTrue(overlaps(layout["info_outer"], generic))
        note = NOTE.read_text()
        self.assertIn("docs/validation/coverage-current.json", note)
        self.assertIn("matrix stale: Source fingerprint differs", note)
        self.assertNotIn("MallocPoolSize", note)
        self.assertEqual(note.count("diff --git"), 1)
        self.assertIn("a/Source/game/saveScreen.lua", note)

    def test_live_save_prompt_matches_info_tiles_and_leaves_time_visible(self):
        layout = pokered_layout()
        _body, boxes, strings, cursor_col = port_draw()
        info = next(box for box in boxes if box[0] == 4 and box[1] == 0)
        self.assertEqual(info, (4, 0, layout["info_inner"][0], layout["info_inner"][1]))
        question = next(box for box in boxes if box[0] == 0 and box[2] == 18)
        yes = next(box for box in boxes if box[2:] == layout["yes_inner"])
        self.assertEqual(yes[0], layout["yes_origin"][0])
        info_rect = outer(*info)
        yes_rect = outer(*yes)
        self.assertFalse(
            overlaps(info_rect, yes_rect),
            f"YES/NO {yes_rect} overlaps the info box {info_rect}; TIME's T is column 5 row 8",
        )
        placed = { (text, col, row) for text, _expr, col, row in strings if text }
        for col, row, word in layout["labels"]:
            if word.startswith("TIME"):
                self.assertIn(("TIME", col, row), placed)
            elif word.startswith("PLAYER"):
                self.assertIn(("PLAYER", col, row), placed)
            elif word.startswith("BADGES"):
                self.assertIn(("BADGES", col, row), placed)
            else:
                dex = next(item for item in placed if item[1] == col and item[2] == row)
                self.assertIn("DEX", dex[0])
        name = next(item for item in strings if item[2] == layout["name"][0] and item[3] == layout["name"][1])
        badges = next(item for item in strings if item[2] == layout["badges"][0] and item[3] == layout["badges"][1])
        dex_count = next(item for item in strings if item[2] == layout["dex"][0] and item[3] == layout["dex"][1])
        clock = next(item for item in strings if item[2] == layout["time_value"][0] and item[3] == layout["time_value"][1])
        self.assertIn("playerName", name[1])
        self.assertIn('"%2d"', badges[1])
        self.assertIn('"%3d"', dex_count[1])
        self.assertIn("playTimeText", clock[1])
        yes_text = next(item for item in strings if item[0] == "YES")
        no_text = next(item for item in strings if item[0] == "NO")
        self.assertEqual((yes_text[2], yes_text[3]), (yes[0] + 2, yes[1] + 1))
        self.assertEqual((no_text[2], no_text[3]), (yes[0] + 2, yes[1] + 3))
        self.assertEqual(cursor_col, layout["cursor"][0])
        for tile in tiles("TIME", 5, 8):
            self.assertFalse(
                yes_rect[0] <= tile[0] <= yes_rect[2] and yes_rect[1] <= tile[1] <= yes_rect[3],
                tile,
            )
        for text in ("Would you like to", "SAVE the game?"):
            line = next(item for item in strings if item[0] == text)
            for tile in tiles(text, line[2], line[3]):
                self.assertFalse(
                    yes_rect[0] <= tile[0] <= yes_rect[2] and yes_rect[1] <= tile[1] <= yes_rect[3],
                    f"{text} tile {tile} is inside YES/NO {yes_rect}",
                )
        self.assertEqual(question[:3], (0, 12, 18))


if __name__ == "__main__":
    unittest.main()
