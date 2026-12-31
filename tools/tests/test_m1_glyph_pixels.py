#!/usr/bin/env python3
"""Pixel hashes of the glyph screens against the merge base.

The host framebuffer runs the merge-base titleIdle.lua and gbFont.lua beside
the working copies. Sheets are the real font PNGs. Two pushContext models
are compared: inherit keeps offset, clip, stencil, and draw mode, and reset
clears those four. A cached 16x16 tile is built only from a canonical
context, so a non-zero offset, a tight clip, and an inverted draw mode stay
on the uncached bake. An inherited stencil has no getter, so a canonical
bake clears it and that one inherit hash is reported rather than required.
"""

from tools.tests import _env as host_env

import hashlib
import struct
import subprocess
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRAME_BYTES = 400 * 240 // 8
SHEETS = {
    "font": ROOT / "Source/images/title/font/font.png",
    "extra": ROOT / "Source/images/title/font/extra.png",
    "ed": ROOT / "Source/images/title/font/ed.png",
}

# Screens drawn with a canonical context. At offset 0 these hashes must
# also agree across the two pushContext models.
CANONICAL = (
    "battle",
    "dialog",
    "yes_1",
    "yes_2",
    "title_menu",
    "continue_box",
    "naming",
    "eacute",
    "ligatures",
    "money",
)
# Drawn with clip or draw mode set. Old and new must still agree.
STATEFUL = ("clip_a", "invert_a")
# Stencil at offset 0 can diverge when pushContext inherits it.
STENCIL = "stencil"

HARNESS = r"""
local model = arg[1]
local order = arg[2]
local titlePath = arg[3]
local fontPath = arg[4]
local sheetDir = arg[5]
local outPath = arg[6]
if model ~= "inherit" and model ~= "reset" then error("model") end
if order ~= "clean" and order ~= "dirty" then error("order") end

local function loadSheet(name)
  local file = assert(io.open(sheetDir .. "/" .. name .. ".bin", "rb"))
  local header = file:read(4)
  local w = string.byte(header, 1) * 256 + string.byte(header, 2)
  local h = string.byte(header, 3) * 256 + string.byte(header, 4)
  local pixels = {}
  for i = 0, w * h - 1 do
    pixels[i] = string.byte(file:read(1))
  end
  file:close()
  local image = {w = w, h = h, pixels = pixels, sheet = true}
  function image:sample(x, y)
    if x < 0 or y < 0 or x >= w or y >= h then return 0 end
    if pixels[y * w + x] == 1 then return 1 end
    return 0
  end
  return image
end

local sheets = {
  font = loadSheet("font"),
  extra = loadSheet("extra"),
  ed = loadSheet("ed"),
}

local function makeImage(w, h, fill)
  local pixels = {}
  for i = 0, w * h - 1 do pixels[i] = fill end
  return {w = w, h = h, pixels = pixels}
end

local screen = makeImage(400, 240, 0)
local COPY = 4
local INVERTED = 5
local stack = {}
local current = {
  target = screen,
  ox = 0, oy = 0,
  cx = 0, cy = 0, cw = 0, ch = 0,
  stencil = nil,
  mode = COPY,
  color = 1,
}

local function snapshot(state)
  return {
    target = state.target,
    ox = state.ox, oy = state.oy,
    cx = state.cx, cy = state.cy, cw = state.cw, ch = state.ch,
    stencil = state.stencil,
    mode = state.mode,
    color = state.color,
  }
end

playdate = { graphics = {
  kColorBlack = 1,
  kColorWhite = 0,
  kColorClear = 3,
  kDrawModeCopy = COPY,
  kDrawModeInverted = INVERTED,
} }
local gfx = playdate.graphics
gfx.image = {}

function gfx.image.new(a, b, c)
  if type(a) == "string" then
    local name = a:match("([^/]+)$")
    local sheet = sheets[name]
    if not sheet then error("missing sheet " .. tostring(a)) end
    return sheet
  end
  local fill = c or 0
  return makeImage(a, b, fill)
end

local function plotValue(x, y, value)
  local tx = x + current.ox
  local ty = y + current.oy
  local target = current.target
  if tx < 0 or ty < 0 or tx >= target.w or ty >= target.h then return end
  if current.cw > 0 and current.ch > 0 then
    if tx < current.cx or ty < current.cy
        or tx >= current.cx + current.cw
        or ty >= current.cy + current.ch then
      return
    end
  end
  local stencil = current.stencil
  if stencil ~= nil then
    local sample = stencil.pixels[ty * stencil.w + tx]
    if sample ~= 0 then return end
  end
  target.pixels[ty * target.w + tx] = value
end

function gfx.drawPixel(x, y)
  plotValue(x, y, current.color)
end

function gfx.fillRect(x, y, w, h)
  if w <= 0 or h <= 0 then return end
  local color = current.color
  for py = y, y + h - 1 do
    for px = x, x + w - 1 do
      plotValue(px, py, color)
    end
  end
end

function gfx.drawRect(x, y, w, h)
  if w <= 0 or h <= 0 then return end
  for px = x, x + w - 1 do
    gfx.drawPixel(px, y)
    gfx.drawPixel(px, y + h - 1)
  end
  for py = y + 1, y + h - 2 do
    gfx.drawPixel(x, py)
    gfx.drawPixel(x + w - 1, py)
  end
end

function gfx.pushContext(image)
  if image == nil then error("pushContext without an image") end
  if image.sealed then error("drew into a cached image") end
  if image.sheet then error("drew into a font sheet") end
  stack[#stack + 1] = snapshot(current)
  current = snapshot(current)
  current.target = image
  if model == "reset" then
    current.ox, current.oy = 0, 0
    current.cx, current.cy, current.cw, current.ch = 0, 0, 0, 0
    current.stencil = nil
    current.mode = COPY
  end
end

function gfx.popContext()
  local image = current.target
  if image ~= screen then image.sealed = true end
  local previous = stack[#stack]
  if not previous then error("popContext without a push") end
  stack[#stack] = nil
  current = previous
end

function gfx.setColor(color) current.color = color end
function gfx.setDrawOffset(x, y) current.ox, current.oy = x, y end
function gfx.getDrawOffset() return current.ox, current.oy end

function gfx.setClipRect(x, y, w, h)
  current.cx = x + current.ox
  current.cy = y + current.oy
  current.cw = w
  current.ch = h
end

function gfx.getClipRect()
  return current.cx - current.ox, current.cy - current.oy, current.cw, current.ch
end

function gfx.clearClipRect()
  current.cw = 0
  current.ch = 0
end

function gfx.setStencilImage(image) current.stencil = image end
function gfx.clearStencil() current.stencil = nil end
function gfx.setImageDrawMode(mode) current.mode = mode end
function gfx.getImageDrawMode() return current.mode end

function gfx.getTextSize(text)
  return (utf8.len(text) or #text) * 8, 16
end

function gfx.drawText(text, x, y)
  local index = 0
  for _, code in utf8.codes(text) do
    for py = 0, 7 do
      for px = 0, 4 do
        if (code + px + py) % 3 == 0 then
          gfx.drawPixel(x + index * 8 + px, y + py)
        end
      end
    end
    index = index + 1
  end
end

local function imageDraw(self, x, y)
  local mode = current.mode
  local pixels = self.pixels
  local width = self.w
  for py = 0, self.h - 1 do
    local row = py * width
    for px = 0, width - 1 do
      local value = pixels[row + px]
      if mode == INVERTED then value = 1 - value end
      plotValue(x + px, y + py, value)
    end
  end
end

local imageMeta = {__index = {draw = imageDraw, sample = function() return 0 end}}
local plainNew = gfx.image.new
function gfx.image.new(a, b, c)
  local image = plainNew(a, b, c)
  if not image.sheet then setmetatable(image, imageMeta) end
  return image
end

function import(name)
  if name == "game/titleIdle" then
    if not TitleIdle then dofile(titlePath) end
  elseif name == "game/drawnText" then
    DrawnText = {install = function() end}
  else
    error("unexpected import " .. tostring(name))
  end
end

dofile(fontPath)

local function resetState()
  current.target = screen
  current.ox, current.oy = 0, 0
  current.cx, current.cy, current.cw, current.ch = 0, 0, 0, 0
  current.stencil = nil
  current.mode = COPY
  current.color = 1
end

local function clearScreen()
  local pixels = screen.pixels
  for i = 0, 400 * 240 - 1 do pixels[i] = 0 end
end

local function pack()
  local parts = {}
  local n = 0
  local acc = 0
  local shift = 128
  local pixels = screen.pixels
  for i = 0, 400 * 240 - 1 do
    if pixels[i] == 1 then acc = acc + shift end
    shift = shift >> 1
    if shift == 0 then
      n = n + 1
      parts[n] = string.char(acc)
      acc = 0
      shift = 128
    end
  end
  return table.concat(parts)
end

local out = assert(io.open(outPath, "wb"))
local function emit(name)
  if #stack ~= 0 then error("unbalanced context in " .. name) end
  out:write(name, "\n")
  out:write(pack())
end

local function hpBar(x, y, w, h, hp, maxHP)
  gfx.setColor(gfx.kColorBlack)
  gfx.drawRect(x, y, w, h)
  local fillW = math.floor((hp / maxHP) * (w - 2))
  if fillW > 0 then gfx.fillRect(x + 1, y + 1, fillW, h - 2) end
end

local function sceneBattle()
  local function side(name, level, originX, originY, hpText)
    GbFont.drawTight(name, originX, originY)
    local tiles = utf8.len(name) or #name
    GbFont.drawTight("L" .. level, originX + 16 * tiles + 8, originY)
    GbFont.drawTight("HP", originX, originY + 18)
    local barX = originX == 8 and 48 or 248
    gfx.setColor(gfx.kColorBlack)
    gfx.fillRect(barX - 4, originY + 20, 4, 10)
    hpBar(barX, originY + 20, 96, 10, 20, 20)
    gfx.setColor(gfx.kColorBlack)
    gfx.fillRect(barX + 96, originY + 20, 4, 10)
    if hpText then
      GbFont.drawTight(hpText, originX, originY + 34)
      gfx.drawRect(originX, originY + 52, 128, 6)
      gfx.fillRect(originX + 1, originY + 53, 40, 4)
    end
  end
  side("MAGIKARP", "5", 8, 8, nil)
  side("CHARMANDER", "5", 232, 96, "20/20")
  GbFont.drawBox(TitleIdle.textBox(0, 12, 18, 4))
  GbFont.drawString("WILD MAGIKARP appeared!", 1, 14)
end

local function sceneDialog()
  gfx.setColor(gfx.kColorWhite)
  gfx.fillRect(0, 234, 400, 6)
  GbFont.drawBox(TitleIdle.textBox(0, 12, 18, 4))
  GbFont.drawString("WILD MAGIKARP", 1, 14)
  GbFont.drawString("appeared!", 1, 16)
  GbFont.drawChar("▼", 18, 16)
end

local function sceneTitle()
  local labels = TitleIdle.mainMenu(true)
  GbFont.drawBox(TitleIdle.mainMenuBox(true, 0))
  for index, cell in ipairs(TitleIdle.mainMenuCells(labels)) do
    if index == 1 then GbFont.drawFitChar(TitleIdle.CURSOR, 1, cell.row) end
    GbFont.drawFitString(cell.label, 2, cell.row)
  end
end

local function sceneContinue()
  GbFont.drawBox(TitleIdle.continueBox())
  local cells = TitleIdle.continueCells("RED", 2, 15, TitleIdle.playTimeText(1, 5))
  for _, cell in ipairs(cells) do
    local spec = nil
    for _, row in ipairs(TitleIdle.CONTINUE_TEXT) do
      if row.label == cell.label then spec = row end
    end
    GbFont.drawFitString(cell.label, spec.labelCol, spec.row)
    GbFont.drawFitString(cell.value, spec.valueCol, spec.row)
  end
end

local NAMING_ROWS = {
  {"A", "B", "C", "D", "E", "F", "G", "H", "I"},
  {"J", "K", "L", "M", "N", "O", "P", "Q", "R"},
  {"S", "T", "U", "V", "W", "X", "Y", "Z", " "},
  {"×", "(", ")", ":", ";", "[", "]", "PK", "MN"},
  {"-", "?", "!", "♂", "♀", "/", ".", ",", "ED"},
}

local function sceneNaming()
  GbFont.drawFitString("YOUR NAME?", 0, 1)
  GbFont.drawFitString("RED", 10, 2)
  GbFont.drawBox(TitleIdle.textBox(0, 4, 18, 9))
  for row, letters in ipairs(NAMING_ROWS) do
    local tileRow = 5 + (row - 1) * 2
    for col, letter in ipairs(letters) do
      local tileCol = 2 + (col - 1) * 2
      if row == 4 and col == 8 then
        GbFont.drawFitChar(TitleIdle.CURSOR, tileCol - 1, tileRow)
      end
      if letter == "PK" or letter == "MN" or letter == "ED" then
        GbFont.drawFitChar(letter, tileCol, tileRow)
      else
        GbFont.drawFitString(letter, tileCol, tileRow)
      end
    end
  end
  GbFont.drawFitString("UPPER CASE", 2, 15)
  GbFont.drawCell("PK", 300, 200)
  GbFont.drawCell("MN", 320, 200)
  GbFont.drawCell("ED", 340, 200)
end

local function sceneEacute()
  GbFont.drawFitString("POKéDEX", 1, 2)
  GbFont.drawString("POKéDEX", 1, 6)
  GbFont.drawTight("POKéDEX", 8, 120)
end

local function sceneLigatures()
  GbFont.drawString("CHARIZARD's", 1, 2)
  GbFont.drawTight("CHARIZARD's", 8, 40)
  GbFont.drawString("'d'l's't'v'r'm", 1, 8)
  GbFont.drawTight("'d'l's't'v'r'm", 8, 140)
end

local function sceneMoney()
  GbFont.drawMoneyLine("¥1234", 8, 8)
  GbFont.drawMoneyLine("   ¥0", 8, 28)
  GbFont.drawMoneyRight("¥99", 200, 48)
  GbFont.drawMoneyLine("MONEY  ¥1234", 8, 80)
end

local function sceneClip()
  gfx.setClipRect(0, 0, 8, 16)
  GbFont.drawTight("A", 0, 0)
  GbFont.drawTight("B", 40, 40)
  GbFont.drawString("A", 1, 1)
end

local function sceneInvert()
  gfx.setImageDrawMode(gfx.kDrawModeInverted)
  GbFont.drawTight("A", 20, 20)
  GbFont.drawString("A", 3, 3)
  GbFont.drawCell("ED", 50, 20)
end

local function sceneStencil()
  local mask = gfx.image.new(400, 240, gfx.kColorWhite)
  gfx.pushContext(mask)
  gfx.setDrawOffset(0, 0)
  gfx.clearClipRect()
  gfx.clearStencil()
  gfx.setImageDrawMode(gfx.kDrawModeCopy)
  gfx.setColor(gfx.kColorBlack)
  gfx.fillRect(0, 0, 8, 240)
  gfx.fillRect(0, 0, 400, 8)
  gfx.popContext()
  gfx.setStencilImage(mask)
  GbFont.drawTight("Q", 40, 40)
  GbFont.drawCell("MN", 80, 40)
end

local scenes = {
  {"battle", sceneBattle},
  {"dialog", sceneDialog},
  {"yes_1", function() GbFont.drawYesNo(1) end},
  {"yes_2", function() GbFont.drawYesNo(2) end},
  {"title_menu", sceneTitle},
  {"continue_box", sceneContinue},
  {"naming", sceneNaming},
  {"eacute", sceneEacute},
  {"ligatures", sceneLigatures},
  {"money", sceneMoney},
  {"clip_a", sceneClip},
  {"invert_a", sceneInvert},
  {"stencil", sceneStencil},
}

local function warmup(dirty)
  if dirty then
    gfx.setDrawOffset(12, -4)
    gfx.setImageDrawMode(gfx.kDrawModeInverted)
    gfx.setClipRect(1, 1, 6, 6)
    local mask = gfx.image.new(400, 240, gfx.kColorBlack)
    gfx.setStencilImage(mask)
  end
  GbFont.drawTight("AZ09 é¥'s", 0, 0)
  GbFont.drawCell("PK", 0, 0)
  GbFont.drawCell("MN", 0, 0)
  GbFont.drawCell("ED", 0, 0)
  resetState()
  clearScreen()
end

warmup(order == "dirty")

for _, offsetName in ipairs({"@0", "@12,-4"}) do
  for _, scene in ipairs(scenes) do
    resetState()
    clearScreen()
    if offsetName == "@12,-4" then gfx.setDrawOffset(12, -4) end
    scene[2]()
    emit(scene[1] .. offsetName)
  end
end
out:write("END\n")
out:close()
"""


def _paeth(left, up, upper_left):
    estimate = left + up - upper_left
    left_distance = abs(estimate - left)
    up_distance = abs(estimate - up)
    upper_distance = abs(estimate - upper_left)
    if left_distance <= up_distance and left_distance <= upper_distance:
        return left
    if up_distance <= upper_distance:
        return up
    return upper_left


def decode_png_ink(path):
    """Return width, height, and one byte per pixel. 1 is black ink."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError("not a png: %s" % path)
    position = 8
    width = height = depth = color = interlace = None
    compressed = []
    while position < len(data):
        length = struct.unpack(">I", data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        chunk = data[position + 8:position + 8 + length]
        position += 12 + length
        if kind == b"IHDR":
            width, height, depth, color, _comp, _filt, interlace = struct.unpack(
                ">IIBBBBB", chunk)
        elif kind == b"IDAT":
            compressed.append(chunk)
        elif kind == b"IEND":
            break
    if depth != 1 or color != 0 or interlace != 0:
        raise AssertionError("unsupported png %s depth=%s color=%s" % (path, depth, color))
    raw = zlib.decompress(b"".join(compressed))
    row_bytes = (width + 7) // 8
    rows = []
    previous = bytearray(row_bytes)
    cursor = 0
    for _ in range(height):
        filter_kind = raw[cursor]
        cursor += 1
        row = bytearray(raw[cursor:cursor + row_bytes])
        cursor += row_bytes
        if filter_kind == 1:
            for x in range(row_bytes):
                left = row[x - 1] if x else 0
                row[x] = (row[x] + left) & 255
        elif filter_kind == 2:
            for x in range(row_bytes):
                row[x] = (row[x] + previous[x]) & 255
        elif filter_kind == 3:
            for x in range(row_bytes):
                left = row[x - 1] if x else 0
                row[x] = (row[x] + ((left + previous[x]) // 2)) & 255
        elif filter_kind == 4:
            for x in range(row_bytes):
                left = row[x - 1] if x else 0
                up = previous[x]
                upper_left = previous[x - 1] if x else 0
                row[x] = (row[x] + _paeth(left, up, upper_left)) & 255
        elif filter_kind != 0:
            raise AssertionError("bad png filter %s" % filter_kind)
        rows.append(row)
        previous = row
    ink = bytearray(width * height)
    for y, row in enumerate(rows):
        for x in range(width):
            bit = (row[x // 8] >> (7 - (x % 8))) & 1
            ink[y * width + x] = 0 if bit else 1
    return width, height, bytes(ink)


def _write_sheets(directory):
    directory.mkdir(parents=True)
    for name, path in SHEETS.items():
        width, height, ink = decode_png_ink(path)
        blob = struct.pack(">HH", width, height) + ink
        (directory / ("%s.bin" % name)).write_bytes(blob)
    return directory


def _check_decoder_against_pil():
    try:
        from PIL import Image
    except ImportError:
        return
    for path in SHEETS.values():
        width, height, ink = decode_png_ink(path)
        image = Image.open(path)
        if image.size != (width, height):
            raise AssertionError("sheet size %s" % path)
        for y in range(height):
            for x in range(width):
                black = image.getpixel((x, y)) == 0
                if black != (ink[y * width + x] == 1):
                    raise AssertionError("sheet polarity %s at %s,%s" % (path, x, y))


def _merge_base():
    completed = subprocess.run(
        ["git", "merge-base", "HEAD", "origin/integration/finish-game"],
        cwd=ROOT, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr)
    return completed.stdout.strip()


def _show(revision, path):
    completed = subprocess.run(
        ["git", "show", "%s:%s" % (revision, path)],
        cwd=ROOT, capture_output=True, check=False)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr.decode("utf-8", "replace"))
    return completed.stdout


def _parse_frames(path):
    data = path.read_bytes()
    frames = {}
    cursor = 0
    while cursor < len(data):
        newline = data.index(b"\n", cursor)
        name = data[cursor:newline].decode("ascii")
        if name == "END":
            return frames
        start = newline + 1
        blob = data[start:start + FRAME_BYTES]
        if len(blob) != FRAME_BYTES:
            raise AssertionError("short frame %s (%s bytes)" % (name, len(blob)))
        if name in frames:
            raise AssertionError("duplicate frame %s" % name)
        frames[name] = blob
        cursor = start + FRAME_BYTES
    raise AssertionError("frame file missing END")


def _run(model, order, title_path, font_path, sheet_dir, harness_path):
    out_path = host_env.scratch_file("frames.bin")
    completed = subprocess.run(
        [host_env.lua_binary(), str(harness_path), model, order,
         str(title_path), str(font_path), str(sheet_dir), str(out_path)],
        cwd=ROOT, capture_output=True)
    if completed.returncode != 0:
        raise AssertionError(
            "lua %s %s failed\n%s\n%s" % (
                model, order,
                completed.stdout.decode("utf-8", "replace"),
                completed.stderr.decode("utf-8", "replace")))
    return _parse_frames(out_path)


def _sha(blob):
    return hashlib.sha256(blob).hexdigest()


def _ink(blob):
    return sum(bin(byte).count("1") for byte in blob)


class GlyphPixelTests(unittest.TestCase):
    def test_screens_match_merge_base_under_both_push_models(self):
        _check_decoder_against_pil()
        base = _merge_base()
        work = host_env.scratch_dir("glyph-pixels")
        sheet_dir = _write_sheets(work / "sheets")
        old_title = work / "titleIdle.old.lua"
        old_font = work / "gbFont.old.lua"
        old_title.write_bytes(_show(base, "Source/game/titleIdle.lua"))
        old_font.write_bytes(_show(base, "Source/game/gbFont.lua"))
        new_title = ROOT / "Source/game/titleIdle.lua"
        new_font = ROOT / "Source/game/gbFont.lua"
        harness = work / "harness.lua"
        harness.write_text(HARNESS)
        versions = {
            "old": (old_title, old_font),
            "new": (new_title, new_font),
        }
        frames = {}
        for version, (title_path, font_path) in versions.items():
            for model in ("inherit", "reset"):
                for order in ("clean", "dirty"):
                    frames[(version, model, order)] = _run(
                        model, order, title_path, font_path, sheet_dir, harness)

        expected = []
        for name in CANONICAL + STATEFUL + (STENCIL,):
            expected.append(name + "@0")
            expected.append(name + "@12,-4")
        sample = frames[("new", "inherit", "clean")]
        missing = [name for name in expected if name not in sample]
        self.assertEqual(missing, [])

        mismatches = []
        order_gaps = []
        for model in ("inherit", "reset"):
            for order in ("clean", "dirty"):
                old = frames[("old", model, order)]
                new = frames[("new", model, order)]
                for name in expected:
                    allowed = name == STENCIL + "@0" and model == "inherit"
                    if old[name] != new[name] and not allowed:
                        mismatches.append(
                            "%s %s %s old=%s new=%s ink %s/%s" % (
                                model, order, name, _sha(old[name]), _sha(new[name]),
                                _ink(old[name]), _ink(new[name])))
            for version in ("old", "new"):
                clean = frames[(version, model, "clean")]
                dirty = frames[(version, model, "dirty")]
                for name in expected:
                    if clean[name] != dirty[name]:
                        order_gaps.append("%s %s %s" % (version, model, name))

        model_gaps = []
        for name in CANONICAL:
            key = name + "@0"
            inherit = frames[("old", "inherit", "clean")][key]
            reset = frames[("old", "reset", "clean")][key]
            if inherit != reset:
                model_gaps.append(name)
        blank = bytes(FRAME_BYTES)
        for name in CANONICAL:
            blob = frames[("new", "inherit", "clean")][name + "@0"]
            self.assertNotEqual(blob, blank, name)

        report = work / "hashes.txt"
        lines = ["merge_base %s" % base]
        inherit_stencil = frames[("old", "inherit", "clean")][STENCIL + "@0"]
        inherit_stencil_new = frames[("new", "inherit", "clean")][STENCIL + "@0"]
        lines.append("stencil_inherit %s" % (
            "same" if inherit_stencil == inherit_stencil_new else "diff"))
        lines.append("stencil_inherit_old %s ink=%s" % (
            _sha(inherit_stencil), _ink(inherit_stencil)))
        lines.append("stencil_inherit_new %s ink=%s" % (
            _sha(inherit_stencil_new), _ink(inherit_stencil_new)))
        reset_stencil_same = (
            frames[("old", "reset", "clean")][STENCIL + "@0"]
            == frames[("new", "reset", "clean")][STENCIL + "@0"])
        lines.append("stencil_reset %s" % ("same" if reset_stencil_same else "diff"))
        for name in expected:
            inherited = frames[("new", "inherit", "clean")][name]
            reset = frames[("new", "reset", "clean")][name]
            lines.append(
                "%s inherit %s ink=%s" % (name, _sha(inherited), _ink(inherited)))
            if inherited != reset:
                lines.append(
                    "%s reset %s ink=%s" % (name, _sha(reset), _ink(reset)))
            else:
                lines.append("%s reset same" % name)
        report.write_text("\n".join(lines) + "\n")
        stable = Path.home() / ".cache/pokemon-tmp/m1-hmem2/glyph-pixel-hashes.txt"
        stable.parent.mkdir(parents=True, exist_ok=True)
        stable.write_text(report.read_text())

        self.assertEqual(order_gaps, [], "first-draw order changed a hash")
        self.assertEqual(model_gaps, [], "canonical screens depend on pushContext")
        self.assertEqual(mismatches, [], "pixels diverged from the merge base")
        self.assertTrue(reset_stencil_same, "reset-model stencil diverged")


if __name__ == "__main__":
    unittest.main()
