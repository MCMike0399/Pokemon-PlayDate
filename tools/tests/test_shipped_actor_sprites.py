"""Production staging must contain every actor sprite a runtime map draws.

The sprite check loads a tree staged by tools.build.stage_production and
resolves key, strip, and every published pose. The file check scans that
tree for static Lua reads. data/zCoast/dialogue.json is a named exception
only while CoastStory.articunoText still has its exact decodeFile call.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import build
from tools.harness.build import overlay_imports

ROOT = Path(__file__).resolve().parents[2]
PROBE_SOURCE = r'''-- Host probe: load staged production content and resolve every runtime-map sprite.
local SOURCE = assert(arg[1], "staged Source directory required")
if SOURCE:sub(-1) ~= "/" then SOURCE = SOURCE .. "/" end

local loaded = {}
local function loadPlaydate(path)
    local handle = assert(io.open(path, "r"))
    local source = assert(handle:read("a"))
    handle:close()
    source = source:gsub("([%w_%.]+)%s*([%+%-])=%s*", "%1 = %1 %2 ")
    return assert(load(source, "@" .. path))
end
function import(name)
    if loaded[name] then return end
    loaded[name] = true
    local path = SOURCE .. name .. ".lua"
    local ok, problem = pcall(loadPlaydate, path)
    if not ok then loaded[name] = nil; error(problem) end
    local chunk = problem
    ok, problem = pcall(chunk)
    if not ok then loaded[name] = nil; error(problem) end
end

local function decodeJson(text)
    local i, n = 1, #text
    local function peek() return text:sub(i, i) end
    local function skip()
        while i <= n and text:sub(i, i):match("%s") do i = i + 1 end
    end
    local parse
    local function parseString()
        i = i + 1
        local out = {}
        while i <= n do
            local c = text:sub(i, i)
            if c == '"' then i = i + 1; return table.concat(out) end
            if c == "\\" then
                local esc = text:sub(i + 1, i + 1)
                local simple = {['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b", f = "\f", n = "\n", r = "\r", t = "\t"}
                if esc == "u" then
                    out[#out + 1] = utf8.char(assert(tonumber(text:sub(i + 2, i + 5), 16)))
                    i = i + 6
                else
                    out[#out + 1] = assert(simple[esc], "bad string escape")
                    i = i + 2
                end
            else
                out[#out + 1] = c
                i = i + 1
            end
        end
        error("unterminated string")
    end
    local function parseNumber()
        local start = i
        if peek() == "-" then i = i + 1 end
        while text:sub(i, i):match("%d") do i = i + 1 end
        if peek() == "." then
            i = i + 1
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        if peek() == "e" or peek() == "E" then
            i = i + 1
            if peek() == "+" or peek() == "-" then i = i + 1 end
            while text:sub(i, i):match("%d") do i = i + 1 end
        end
        local raw = text:sub(start, i - 1)
        return math.tointeger(assert(tonumber(raw))) or tonumber(raw)
    end
    function parse()
        skip()
        local c = peek()
        if c == '"' then return parseString() end
        if c == "-" or c:match("%d") then return parseNumber() end
        if text:sub(i, i + 3) == "true" then i = i + 4; return true end
        if text:sub(i, i + 4) == "false" then i = i + 5; return false end
        if text:sub(i, i + 3) == "null" then i = i + 4; return nil end
        if c == "[" then
            i = i + 1
            local array = {}
            skip()
            if peek() == "]" then i = i + 1; return array end
            while true do
                array[#array + 1] = parse()
                skip()
                local mark = peek()
                if mark == "]" then i = i + 1; return array end
                assert(mark == ",", "expected comma")
                i = i + 1
            end
        end
        if c == "{" then
            i = i + 1
            local object = {}
            skip()
            if peek() == "}" then i = i + 1; return object end
            while true do
                skip()
                assert(peek() == '"', "expected key")
                local key = parseString()
                skip()
                assert(peek() == ":", "expected colon")
                i = i + 1
                local value = parse()
                if value ~= nil then object[key] = value end
                skip()
                local mark = peek()
                if mark == "}" then i = i + 1; return object end
                assert(mark == ",", "expected comma")
                i = i + 1
            end
        end
        error("unexpected json at " .. tostring(i))
    end
    local value = parse()
    skip()
    assert(i > n, "trailing json")
    return value
end

local function readAll(path)
    local handle = io.open(path, "r")
    if not handle then return nil end
    local text = handle:read("a")
    handle:close()
    return text
end

json = {}
function json.decode(text) return decodeJson(text) end
function json.decodeFile(fileOrPath)
    local text
    if type(fileOrPath) == "string" then
        local path = fileOrPath
        if path:sub(1, 1) ~= "/" then path = SOURCE .. path end
        text = readAll(path)
        if not text then return nil end
    else
        if fileOrPath.read then
            text = fileOrPath:read("a")
            if text == nil then text = fileOrPath:read() end
        end
        if not text then return nil end
    end
    return decodeJson(text)
end

playdate = {
    file = { kFileRead = 3 },
    graphics = {},
}
function playdate.file.open(path)
    local full = path
    if type(path) == "string" and path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    local text = readAll(full)
    if not text then return nil end
    local pos = 1
    local file = {}
    function file:read(count)
        if count == "a" or count == "*a" or count == nil then
            local chunk = text:sub(pos)
            pos = #text + 1
            return chunk
        end
        local chunk = text:sub(pos, pos + count - 1)
        pos = pos + #chunk
        if chunk == "" then return nil end
        return chunk
    end
    function file:close() end
    return file
end
function playdate.file.exists(path)
    local full = path
    if path:sub(1, 1) ~= "/" then full = SOURCE .. path end
    return readAll(full) ~= nil
end

SpriteFactory = {
    npc = { rival = { down = {protected = true}, up = {protected = true}, left = {protected = true}, right = {protected = true} } },
    makeSprite = function(grid)
        assert(type(grid) == "table" and #grid > 0, "empty sprite grid")
        return { rows = #grid }
    end,
    flipped = function(image) return { flipped = image } end,
}

import("game/shippedDataPolicy")
import("world/sourceMaps")
import("game/sourceEvents")
import("data/ceruleanContent")
import("world/sliceSprites")
import("data/pewterSlice")
import("world/pewterSprites")

local function registerProductionPackages()
    CeruleanContent.registerPackage("vermilion", "data/vermilionPreparation/")
    local function unused() error("region declaration should register this package") end
    CeruleanContent.registerPackage("midgameEast", "data/midgameEast/", unused, "hideout-tower-midgameEast-v1")
    CeruleanContent.registerPackage("midgameSouth", "data/midgameSouth/", unused, "hideout-tower-midgameSouth-v1")
    CeruleanContent.registerPackage("midgameSaffron", "data/midgameSaffron/", unused, "hideout-tower-midgameSaffron-v1")
end
registerProductionPackages()

local function faces(strip, pose)
    local tableForPose = pose == "stand" and strip.standing or strip.walking
    local found = {}
    for direction in pairs(tableForPose or {}) do
        found[#found + 1] = direction
    end
    if not strip.fixed and tableForPose and tableForPose.left and not tableForPose.right then
        found[#found + 1] = "right"
    end
    table.sort(found)
    return found
end

local function resolveSource(mapName, sprite)
    local key = CeruleanContent.key(sprite)
    local strip = CeruleanContent.sprite(sprite)
    assert(type(key) == "string" and key ~= "", mapName .. " " .. sprite .. " key")
    assert(type(strip) == "table" and type(strip.frames) == "table", mapName .. " " .. sprite .. " sprite")
    local poses = 0
    for _, pose in ipairs({"stand", "walk", "alternate"}) do
        for _, facing in ipairs(faces(strip, pose)) do
            local image = CeruleanContent.poseImage(sprite, pose, facing)
            assert(image ~= nil, mapName .. " " .. sprite .. " " .. pose .. " " .. facing)
            poses = poses + 1
        end
    end
    assert(poses > 0, mapName .. " " .. sprite .. " published no pose")
    return poses
end

local maps = assert(json.decodeFile("data/sourceMaps.json"), "missing source map manifest").maps
local names = {}
for name in pairs(maps) do names[#names + 1] = name end
table.sort(names)

local failures = {}
local resolved = 0
local function check(mapName, sprite, fn)
    local ok, err = pcall(fn)
    if ok then
        resolved = resolved + 1
    else
        failures[#failures + 1] = mapName .. " " .. tostring(sprite) .. ": " .. tostring(err):gsub("\n", " ")
    end
end

for _, name in ipairs(names) do
    local entry = maps[name]
    local runtime = assert(json.decodeFile("data/sourceMapCache/runtime-" .. name .. ".json"), "missing runtime map " .. name)
    local objects = runtime.definition.events.objects
    if entry.profile == "source" then
        for _, event in ipairs(objects) do
            check(name, event.sprite, function() resolveSource(name, event.sprite) end)
        end
    elseif entry.profile == "viridian" then
        local sources = {}
        for _, event in ipairs(objects) do sources[#sources + 1] = event.sprite end
        print(name .. " sprites " .. table.concat(sources, ","))
        check(name, table.concat(sources, ","), function()
            SliceSprites.install(sources)
            for _, sprite in ipairs(sources) do
                local key = SliceSprites.key(sprite)
                if sprite == "SPRITE_GAMBLER_ASLEEP" then
                    print("GAMBLER_ASLEEP key " .. tostring(key))
                end
                assert(type(key) == "string" and SpriteFactory.npc[key] ~= nil, name .. " " .. sprite .. " pose")
            end
        end)
    elseif entry.profile == "pewter" then
        check(name, "pewter", function()
            PewterSprites.installFor(runtime.definition)
            for _, event in ipairs(objects) do
                local key = PewterSprites.key(event.sprite)
                assert(SpriteFactory.npc[key] ~= nil, name .. " " .. event.sprite .. " pose")
            end
        end)
    else
        failures[#failures + 1] = name .. " unknown profile " .. tostring(entry.profile)
    end
end

print("resolved " .. resolved .. " sprites across " .. #names .. " runtime maps")
print("failures " .. #failures)
for _, line in ipairs(failures) do
    print("FAIL " .. line)
end
if #failures > 0 then os.exit(1) end
'''

# Removal condition: delete this once game/coastStory.lua no longer contains it.
# PR #57 is the change that removes the read.
COAST_READ = 'json.decodeFile("data/zCoast/dialogue.json")'
COAST_PATH = "data/zCoast/dialogue.json"
FILE_SUFFIXES = (
    "", ".png", ".gif", ".wav", ".pda", ".aiff", ".json",
    ".pdi", ".pdt", ".pdv", ".bin", ".imd",
)
READ_PATTERNS = (
    ("playdate", "graphics", "imagetable", "new"),
    ("playdate", "graphics", "image", "new"),
    ("playdate", "sound", "sampleplayer", "new"),
    ("playdate", "sound", "fileplayer", "new"),
    ("playdate", "sound", "sample", "new"),
    ("playdate", "file", "open"),
    ("gfx", "imagetable", "new"),
    ("sound", "sampleplayer", "new"),
    ("sound", "fileplayer", "new"),
    ("json", "decodeFile"),
    ("gfx", "image", "new"),
    ("sound", "sample", "new"),
    ("readBundleJSON",),
    ("decodeFile",),
    ("openBundle",),
)
EXISTS_PATTERNS = (("playdate", "file", "exists"),)
LOCAL_WINDOW = 800


def lua_binary():
    return os.environ.get("LUA") or "lua5.4"


def file_ships(root, relative):
    if not relative or relative.startswith("/") or "\n" in relative or "\x00" in relative:
        return False
    for suffix in FILE_SUFFIXES:
        if (root / (relative + suffix)).is_file():
            return True
    return False


def _long_bracket_end(text, start):
    """Return the index after a long bracket that opens at start, or None."""
    if start >= len(text) or text[start] != "[":
        return None
    level = 0
    cursor = start + 1
    while cursor < len(text) and text[cursor] == "=":
        level += 1
        cursor += 1
    if cursor >= len(text) or text[cursor] != "[":
        return None
    close = "]" + ("=" * level) + "]"
    end = text.find(close, cursor + 1)
    if end < 0:
        return len(text)
    return end + len(close)


def _skip_comment(text, start):
    cursor = start + 2
    if cursor < len(text) and text[cursor] == "[":
        end = _long_bracket_end(text, cursor)
        if end is not None:
            return end
    end = text.find("\n", cursor)
    return len(text) if end < 0 else end + 1


def _read_short_string(text, start):
    quote = text[start]
    cursor = start + 1
    chars = []
    simple = {
        "n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'",
        "a": "\a", "b": "\b", "f": "\f", "v": "\v",
    }
    while cursor < len(text):
        char = text[cursor]
        if char == "\\":
            if cursor + 1 >= len(text):
                break
            escaped = text[cursor + 1]
            chars.append(simple.get(escaped, escaped))
            cursor += 2
            continue
        if char == quote:
            return "".join(chars), cursor + 1
        if char == "\n":
            break
        chars.append(char)
        cursor += 1
    return "".join(chars), cursor


def tokenize(text):
    tokens = []
    cursor = 0
    length = len(text)
    while cursor < length:
        char = text[cursor]
        if char in " \t\r\n":
            cursor += 1
            continue
        if char == "-" and cursor + 1 < length and text[cursor + 1] == "-":
            cursor = _skip_comment(text, cursor)
            continue
        if char in "\"'":
            start = cursor
            value, cursor = _read_short_string(text, cursor)
            tokens.append(("str", value, start))
            continue
        if char == "[":
            end = _long_bracket_end(text, cursor)
            if end is not None:
                tokens.append(("str", "", cursor))
                cursor = end
                continue
        if char.isalpha() or char == "_":
            end = cursor + 1
            while end < length and (text[end].isalnum() or text[end] == "_"):
                end += 1
            tokens.append(("id", text[cursor:end], cursor))
            cursor = end
            continue
        if char == "." and cursor + 1 < length and text[cursor + 1] == ".":
            tokens.append(("op", "..", cursor))
            cursor += 2
            continue
        tokens.append(("sym", char, cursor))
        cursor += 1
    return tokens


def _dotted(tokens, index, parts):
    cursor = index
    for part_index, part in enumerate(parts):
        if cursor >= len(tokens) or tokens[cursor][0] != "id" or tokens[cursor][1] != part:
            return None
        cursor += 1
        if part_index + 1 < len(parts):
            if cursor >= len(tokens) or tokens[cursor][1] != ".":
                return None
            cursor += 1
    return cursor


def _match_call(tokens, index):
    for pattern in EXISTS_PATTERNS:
        end = _dotted(tokens, index, pattern)
        if end is not None and end < len(tokens) and tokens[end][1] == "(":
            return end, "exists"
    for pattern in READ_PATTERNS:
        end = _dotted(tokens, index, pattern)
        if end is not None and end < len(tokens) and tokens[end][1] == "(":
            kind = "open" if pattern[-1] == "open" else "read"
            return end, kind
    return None


def _complete_argument(tokens, paren):
    index = paren + 1
    if index >= len(tokens):
        return None
    kind, value, offset = tokens[index][0], tokens[index][1], tokens[index][2]
    if kind not in ("str", "id"):
        return None
    if index + 1 < len(tokens) and tokens[index + 1][1] == "..":
        return None
    if index + 1 >= len(tokens) or tokens[index + 1][1] not in (",", ")"):
        return None
    return kind, value, offset, index


def _mode_text(tokens, argument_index):
    if argument_index + 1 >= len(tokens) or tokens[argument_index + 1][1] != ",":
        return None
    cursor = argument_index + 2
    parts = []
    depth = 0
    while cursor < len(tokens):
        token = tokens[cursor][1]
        if token == "(":
            depth += 1
        elif token == ")":
            if depth == 0:
                break
            depth -= 1
        elif token == "," and depth == 0:
            break
        parts.append(token)
        cursor += 1
    return "".join(parts)


def _open_is_static_read(mode):
    if mode is None:
        return True
    if "kFileWrite" in mode or "kFileAppend" in mode:
        return False
    if "kFileRead" in mode:
        return True
    return False


def _skip_const(tokens, index):
    if index < len(tokens) and tokens[index][1] == "<":
        if (index + 2 < len(tokens) and tokens[index + 1][1] == "const"
                and tokens[index + 2][1] == ">"):
            return index + 3
        return None
    return index


def _string_list(tokens, brace):
    cursor = brace + 1
    strings = []
    if cursor < len(tokens) and tokens[cursor][1] == "}":
        return strings, cursor
    while cursor < len(tokens):
        if tokens[cursor][0] != "str":
            return None
        strings.append(tokens[cursor][1])
        cursor += 1
        if cursor < len(tokens) and tokens[cursor][1] == ",":
            cursor += 1
            if cursor < len(tokens) and tokens[cursor][1] == "}":
                return strings, cursor
            continue
        if cursor < len(tokens) and tokens[cursor][1] == "}":
            return strings, cursor
        return None
    return None


def _local_bindings(tokens):
    strings = []
    tables = {}
    index = 0
    while index < len(tokens):
        if tokens[index][1] != "local" or index + 1 >= len(tokens) or tokens[index + 1][0] != "id":
            index += 1
            continue
        name = tokens[index + 1][1]
        cursor = _skip_const(tokens, index + 2)
        if cursor is None:
            index += 1
            continue
        if cursor + 1 < len(tokens) and tokens[cursor][1] == "=" and tokens[cursor + 1][0] == "str":
            if cursor + 2 >= len(tokens) or tokens[cursor + 2][1] != "..":
                strings.append((name, tokens[cursor + 1][1], tokens[cursor + 1][2]))
        elif cursor + 1 < len(tokens) and tokens[cursor][1] == "=" and tokens[cursor + 1][1] == "{":
            parsed = _string_list(tokens, cursor + 1)
            if parsed is not None:
                tables[name] = parsed[0]
                index = parsed[1]
                continue
        index += 1
    return strings, tables


def _for_loops(tokens):
    loops = []
    for index, token in enumerate(tokens):
        if token[1] != "for":
            continue
        cursor = index + 1
        if cursor >= len(tokens) or tokens[cursor][0] != "id":
            continue
        var = tokens[cursor][1]
        cursor += 1
        if cursor < len(tokens) and tokens[cursor][1] == ",":
            cursor += 1
            if cursor >= len(tokens) or tokens[cursor][0] != "id":
                continue
            var = tokens[cursor][1]
            cursor += 1
        if cursor + 4 >= len(tokens) or tokens[cursor][1] != "in":
            continue
        if tokens[cursor + 1][1] not in ("ipairs", "pairs"):
            continue
        if (tokens[cursor + 2][1] != "(" or tokens[cursor + 3][0] != "id"
                or tokens[cursor + 4][1] != ")"):
            continue
        loops.append((var, tokens[cursor + 3][1], token[2]))
    return loops


def _nearest_string(bindings, name, offset):
    best = None
    for bound_name, value, bound_at in bindings:
        if bound_name != name or bound_at >= offset or offset - bound_at > LOCAL_WINDOW:
            continue
        if best is None or bound_at > best[2]:
            best = (bound_name, value, bound_at)
    return None if best is None else best[1]


def scan_lua(text, filename):
    tokens = tokenize(text)
    calls = []
    index = 0
    while index < len(tokens):
        matched = _match_call(tokens, index)
        if matched is None:
            index += 1
            continue
        paren, kind = matched
        argument = _complete_argument(tokens, paren)
        if argument is not None:
            arg_kind, value, offset, arg_index = argument
            include = True
            if kind == "open" and not _open_is_static_read(_mode_text(tokens, arg_index)):
                include = False
            if include and value != "":
                calls.append((kind, arg_kind, value, offset))
        index = paren + 1
    bindings, tables = _local_bindings(tokens)
    loops = _for_loops(tokens)
    exists = set()
    reads = []
    for kind, arg_kind, value, offset in calls:
        path = value if arg_kind == "str" else _nearest_string(bindings, value, offset)
        if path is None:
            continue
        if kind == "exists":
            exists.add(path)
        else:
            reads.append((path, offset))
    for var, table_name, offset in loops:
        paths = tables.get(table_name)
        if not paths:
            continue
        used = any(
            arg_kind == "id" and value == var and kind != "exists"
            and offset <= call_offset <= offset + LOCAL_WINDOW
            for kind, arg_kind, value, call_offset in calls
        )
        if not used:
            continue
        for path in paths:
            reads.append((path, offset))
    hits = []
    for path, offset in reads:
        if path == "":
            continue
        hits.append({
            "path": path,
            "file": filename,
            "line": text.count("\n", 0, offset) + 1,
            "optional": path in exists,
        })
    return hits


def scan_source(root):
    hits = []
    for path in sorted(root.rglob("*.lua")):
        text = path.read_text(encoding="utf-8")
        hits.extend(scan_lua(text, path.relative_to(root).as_posix()))
    return hits


def unshipped(root, hits):
    required = []
    optional = []
    seen = set()
    for hit in hits:
        key = (hit["path"], hit["optional"], hit["file"], hit["line"])
        if key in seen or file_ships(root, hit["path"]):
            continue
        seen.add(key)
        if hit["optional"]:
            optional.append(hit)
        else:
            required.append(hit)
    return required, optional


class ShippedActorSpriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.makedirs("/var/tmp/m1-ship-sprites", exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(
            dir="/var/tmp/m1-ship-sprites", prefix="staged-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.stage = Path(cls.temporary.name)
        cls.source = build.stage_production(ROOT, cls.stage)

    def test_runtime_map_sprites_resolve_key_strip_and_poses(self):
        probe = self.stage / "resolve-sprites.lua"
        probe.write_text(PROBE_SOURCE)
        result = subprocess.run(
            [lua_binary(), str(probe), str(self.source)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)
        self.assertIn("across 222 runtime maps", result.stdout)
        self.assertIn("failures 0", result.stdout)
        self.assertIn("GAMBLER_ASLEEP key ", result.stdout)

    def test_staged_lua_reads_name_files_that_ship(self):
        coast = (self.source / "game/coastStory.lua").read_text(encoding="utf-8")
        self.assertIn(
            COAST_READ,
            coast,
            "temporary exception for data/zCoast/dialogue.json is stale; "
            "coastStory.lua no longer has that read, so remove the exception",
        )
        hits = scan_source(self.source)
        self.assertIn(COAST_PATH, {hit["path"] for hit in hits})
        required, optional = unshipped(self.source, hits)
        if optional:
            print("optional unshipped reads: " + ", ".join(
                sorted({hit["path"] for hit in optional})))
        unexpected = [hit for hit in required if hit["path"] != COAST_PATH]
        lines = [
            "{path} ({file}:{line})".format(**hit) for hit in unexpected
        ]
        self.assertEqual(
            lines,
            [],
            "staged production Lua reads files that were not shipped:\n" + "\n".join(lines),
        )


class ProductionReadRuleTests(unittest.TestCase):
    def test_complete_string_reads_ignore_concatenation_and_optional_files(self):
        os.makedirs("/var/tmp/m1-ship-sprites", exist_ok=True)
        with tempfile.TemporaryDirectory(dir="/var/tmp/m1-ship-sprites", prefix="scan-") as temporary:
            root = Path(temporary)
            (root / "data").mkdir()
            (root / "images").mkdir()
            (root / "data/present.json").write_text("{}\n")
            (root / "images/logo.png").write_text("png\n")
            (root / "sample.lua").write_text(
                "\n".join([
                    'local EXTRA <const> = {',
                    '    "missing/catalog.json",',
                    "}",
                    "for _, path in ipairs(EXTRA) do",
                    "    json.decodeFile(path)",
                    "end",
                    'json.decodeFile("data/present.json")',
                    'json.decodeFile("missing/direct.json")',
                    'json.decodeFile("data/prefix/" .. name .. ".json")',
                    "gfx.image.new(32, 32, gfx.kColorWhite)",
                    'gfx.image.new("images/logo")',
                    'local scenes = "data/scenes.json"',
                    "json.decodeFile(scenes)",
                    'if playdate.file.exists("optional.json") then',
                    '    json.decodeFile("optional.json")',
                    "end",
                    'playdate.file.open("boot-trace.tsv", mode)',
                    '-- json.decodeFile("missing/comment.json")',
                    '"json.decodeFile(\\"missing/string.json\\")"',
                    "",
                ])
            )
            hits = scan_source(root)
            found = {hit["path"] for hit in hits}
            required, optional = unshipped(root, hits)
            self.assertEqual(
                sorted({hit["path"] for hit in required}),
                ["data/scenes.json", "missing/catalog.json", "missing/direct.json"],
            )
            self.assertEqual(sorted({hit["path"] for hit in optional}), ["optional.json"])
            self.assertIn("data/present.json", found)
            self.assertIn("images/logo", found)
            self.assertNotIn("data/prefix/", found)
            self.assertNotIn("boot-trace.tsv", found)
            self.assertNotIn("missing/comment.json", found)
            self.assertNotIn("missing/string.json", found)

    def test_journey_overlay_drops_excluded_sidecars(self):
        os.makedirs("/var/tmp/m1-ship-sprites", exist_ok=True)
        with tempfile.TemporaryDirectory(dir="/var/tmp/m1-ship-sprites", prefix="journey-") as temporary:
            source = Path(temporary) / "Source"
            (source / "data/zCoast").mkdir(parents=True)
            (source / "data/zEndgame").mkdir()
            (source / "data/sourceMaps.json").write_text("{}\n")
            (source / "data/zCoast/dialogue.json").write_text("{}\n")
            (source / "data/zEndgame/sprites.json").write_text("{}\n")
            (source / "main.lua").write_bytes((ROOT / "Source/main.lua").read_bytes())
            overlay_imports(source, journey=True)
            self.assertFalse((source / "data/zCoast/dialogue.json").exists())
            self.assertTrue((source / "data/zEndgame/sprites.json").is_file())
            self.assertTrue((source / "data/sourceMaps.json").is_file())
