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
    local player = originX ~= 8
    GbFont.drawTight(name, originX, originY)
    local tiles = utf8.len(name) or #name
    local markX = player and (originX + 64) or (originX + 16 * tiles + 8)
    local markY = player and (originY + 16) or originY
    local hpY = player and (originY + 32) or (originY + 18)
    GbFont.drawTight("L" .. level, markX, markY)
    GbFont.drawTight("HP", originX, hpY)
    local barX = originX + 40
    gfx.setColor(gfx.kColorBlack)
    gfx.fillRect(barX - 4, hpY + 2, 4, 10)
    hpBar(barX, hpY + 2, 96, 10, 20, 20)
    gfx.setColor(gfx.kColorBlack)
    gfx.fillRect(barX + 96, hpY + 2, 4, 10)
    if hpText then
      GbFont.drawTight(hpText, originX, hpY + 16)
      gfx.drawRect(originX, hpY + 34, 128, 6)
      gfx.fillRect(originX + 1, hpY + 35, 40, 4)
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

    def test_hp_label_cells_match_the_glyphs_and_clear_the_bar(self):
        report = _hud_report()
        for case in ("squirtle", "rattata"):
            row = report[case]
            self.assertEqual(row["hp_match"], "1", report["raw"])
            self.assertEqual(row["bar_hits"], "0", report["raw"])
            self.assertEqual(row["texture_hits"], "0", report["raw"])
            self.assertEqual(row["name_match"], "1", report["raw"])
            self.assertEqual(row["mark_match"], "1", report["raw"])

    def test_ten_character_name_and_level_100_stay_on_screen(self):
        report = _hud_report()
        for case in ("charm100", "charm100-enemy", "charmpsn"):
            row = report[case]
            self.assertEqual(row["name_match"], "1", report["raw"])
            self.assertEqual(row["mark_match"], "1", report["raw"])
            self.assertLessEqual(int(row["name_right"]), 400, report["raw"])
            self.assertLessEqual(int(row["mark_right"]), 400, report["raw"])
            self.assertLess(int(row["bottom"]), 170, report["raw"])
            self.assertEqual(row["hp_match"], "1", report["raw"])
            self.assertEqual(row["bar_hits"], "0", report["raw"])
            self.assertEqual(row["texture_hits"], "0", report["raw"])


_HUD_CACHE = {}


def _hud_report():
    cached = _HUD_CACHE.get("report")
    if cached is not None:
        return cached
    work = host_env.scratch_dir("hud-pixels")
    sheet_dir = _write_sheets(work / "sheets")
    harness = work / "hud.lua"
    harness.write_text(HUD_PROBE)
    out_path = work / "report.txt"
    completed = subprocess.run(
        [host_env.lua_binary(), str(harness), str(sheet_dir), str(out_path)],
        cwd=ROOT, capture_output=True)
    raw = out_path.read_text() if out_path.exists() else ""
    if completed.returncode != 0:
        raise AssertionError(
            "hud probe failed\n%s\n%s\n%s" % (
                raw,
                completed.stdout.decode("utf-8", "replace"),
                completed.stderr.decode("utf-8", "replace")))
    report = {"raw": raw}
    for line in raw.splitlines():
        if not line.startswith("CASE "):
            continue
        parts = line.split()
        row = {"case": parts[1]}
        for item in parts[2:]:
            key, value = item.split("=", 1)
            row[key] = value
        report[parts[1]] = row
    _HUD_CACHE["report"] = report
    return report


HUD_PROBE = r"""
local sheetDir = arg[1]
local outPath = arg[2]
local titlePath = "Source/game/titleIdle.lua"
local fontPath = "Source/game/gbFont.lua"

local function loadSheet(name)
  local file = assert(io.open(sheetDir .. "/" .. name .. ".bin", "rb"))
  local header = file:read(4)
  local w = string.byte(header, 1) * 256 + string.byte(header, 2)
  local h = string.byte(header, 3) * 256 + string.byte(header, 4)
  local pixels = {}
  for i = 0, w * h - 1 do pixels[i] = string.byte(file:read(1)) end
  file:close()
  local image = {w = w, h = h, pixels = pixels, sheet = true}
  function image:sample(x, y)
    if x < 0 or y < 0 or x >= w or y >= h then return 0 end
    if pixels[y * w + x] == 1 then return 1 end
    return 0
  end
  return image
end

local sheets = {font = loadSheet("font"), extra = loadSheet("extra"), ed = loadSheet("ed")}

local function makeImage(w, h, fill)
  local pixels = {}
  for i = 0, w * h - 1 do pixels[i] = fill end
  return {w = w, h = h, pixels = pixels}
end

local screen = makeImage(400, 240, 0)
local COPY = 4
local stack = {}
local current = {
  target = screen, ox = 0, oy = 0, cx = 0, cy = 0, cw = 0, ch = 0,
  mode = COPY, color = 1,
}
local drawing = false
local draws = {}
local rects = {}

local function snapshot(state)
  return {
    target = state.target, ox = state.ox, oy = state.oy,
    cx = state.cx, cy = state.cy, cw = state.cw, ch = state.ch,
    mode = state.mode, color = state.color,
  }
end

playdate = {graphics = {
  kColorBlack = 1, kColorWhite = 0, kColorClear = 3,
  kDrawModeCopy = COPY,
}}
local gfx = playdate.graphics
gfx.image = {}

function gfx.image.new(a, b, c)
  if type(a) == "string" then
    local name = a:match("([^/]+)$")
    local sheet = sheets[name]
    if not sheet then error("missing sheet " .. tostring(a)) end
    return sheet
  end
  return makeImage(a, b, c or 0)
end

local function plotValue(x, y, value)
  local tx = x + current.ox
  local ty = y + current.oy
  local target = current.target
  if tx < 0 or ty < 0 or tx >= target.w or ty >= target.h then return end
  target.pixels[ty * target.w + tx] = value
end

function gfx.drawPixel(x, y)
  plotValue(x, y, current.color)
end

function gfx.setColor(color) current.color = color end
function gfx.getDrawOffset() return current.ox, current.oy end
function gfx.setDrawOffset(x, y) current.ox, current.oy = x, y end
function gfx.getImageDrawMode() return current.mode end
function gfx.setImageDrawMode(mode) current.mode = mode end
function gfx.getClipRect()
  return current.cx - current.ox, current.cy - current.oy, current.cw, current.ch
end
function gfx.clearClipRect() current.cw, current.ch = 0, 0 end
function gfx.clearStencil() end
function gfx.setStencilImage() end

function gfx.fillRect(x, y, w, h)
  if w <= 0 or h <= 0 then return end
  if drawing and current.target == screen and current.color == 1 then
    rects[#rects + 1] = {kind = "fill", x = x, y = y, w = w, h = h}
  end
  for py = y, y + h - 1 do
    for px = x, x + w - 1 do plotValue(px, py, current.color) end
  end
end

function gfx.drawRect(x, y, w, h)
  if w <= 0 or h <= 0 then return end
  if drawing and current.target == screen and current.color == 1 then
    rects[#rects + 1] = {kind = "border", x = x, y = y, w = w, h = h}
  end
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
  stack[#stack + 1] = snapshot(current)
  current = snapshot(current)
  current.target = image
  current.ox, current.oy = 0, 0
  current.cx, current.cy, current.cw, current.ch = 0, 0, 0, 0
  current.mode = COPY
end

function gfx.popContext()
  local previous = stack[#stack]
  stack[#stack] = nil
  if not previous then error("popContext") end
  current = previous
end

local imageMeta = {__index = {
  draw = function(self, x, y)
    for py = 0, self.h - 1 do
      local row = py * self.w
      for px = 0, self.w - 1 do
        plotValue(x + px, y + py, self.pixels[row + px])
      end
    end
  end,
  sample = function() return 0 end,
}}
local plainNew = gfx.image.new
function gfx.image.new(a, b, c)
  local image = plainNew(a, b, c)
  if not image.sheet then setmetatable(image, imageMeta) end
  return image
end

function import(name)
  if name == "game/titleIdle" then
    if not TitleIdle then dofile(titlePath) end
  elseif name == "game/gbFont" then
    if not GbFont then dofile(fontPath) end
  elseif name == "game/drawnText" then
    DrawnText = {install = function() end}
  elseif name == "battle/captureAnimation" then
    return
  else
    error("unexpected import " .. tostring(name))
  end
end

function Class(name)
  local cls = {}
  cls.__index = cls
  setmetatable(cls, {__call = function() return setmetatable({}, cls) end})
  _G[name] = cls
  return cls
end

dofile("Source/battle/battleScene.lua")
local realDraw = GbFont.drawTight
function GbFont.drawTight(text, x, y)
  if drawing then draws[#draws + 1] = {text = text, x = x, y = y} end
  realDraw(text, x, y)
end

local scene = setmetatable({
  battle = {
    presentationVitals = function(_, who) return who.level, who.hp, who.maxHP end,
  },
  displayVitals = {},
  activePresentation = nil,
}, BattleScene)

local function clearScreen()
  local pixels = screen.pixels
  for i = 0, 400 * 240 - 1 do pixels[i] = 0 end
end

local function sample(image, x, y)
  if x < 0 or y < 0 or x >= image.w or y >= image.h then return 0 end
  return image.pixels[y * image.w + x]
end

local function findDraw(text)
  for index = 1, #draws do
    if draws[index].text == text then return draws[index] end
  end
  return nil
end

local function matches(text, x, y)
  local tiles = utf8.len(text) or #text
  local ref = makeImage(tiles * 16, 16, 0)
  local saved = current.target
  current.target = ref
  realDraw(text, 0, 0)
  current.target = saved
  for tile = 0, tiles - 1 do
    for py = 0, 15 do
      for px = 0, 15 do
        local sx = tile * 16 + px
        if sample(ref, sx, py) ~= sample(screen, x + sx, y + py) then
          return false
        end
      end
    end
  end
  return true
end

local function hitsCell(kind, rx, ry, rw, rh, cx, cy)
  local function covers(x, y, w, h)
    return x < cx + 16 and x + w > cx and y < cy + 16 and y + h > cy
  end
  if kind == "fill" then return covers(rx, ry, rw, rh) end
  if covers(rx, ry, rw, 1) then return true end
  if rh > 1 and covers(rx, ry + rh - 1, rw, 1) then return true end
  if covers(rx, ry, 1, rh) then return true end
  if rw > 1 and covers(rx + rw - 1, ry, 1, rh) then return true end
  return false
end

local report = {}

local function ground()
  for x = 0, 400, 12 do
    for y = 95, 168, 10 do
      local jitter = (x * 7 + y * 3) % 11
      if jitter < 3 then
        local px = x + jitter * 2
        local py = y + jitter
        if px >= 0 and py >= 0 and px < 400 and py < 240 then
          screen.pixels[py * 400 + px] = 1
        end
      end
    end
  end
end

local function textureHits()
  local hits = 0
  for _, rect in ipairs(rects) do
    if rect.kind == "border" then
      local fill = nil
      for _, other in ipairs(rects) do
        if other.kind == "fill" and other.x == rect.x + 1 and other.y == rect.y + 1
            and other.x + other.w <= rect.x + rect.w - 1
            and other.y + other.h <= rect.y + rect.h - 1 then
          fill = other
        end
      end
      for y = rect.y + 1, rect.y + rect.h - 2 do
        for x = rect.x + 1, rect.x + rect.w - 2 do
          local inFill = fill and x >= fill.x and x < fill.x + fill.w
              and y >= fill.y and y < fill.y + fill.h
          if not inFill and screen.pixels[y * 400 + x] == 1 then
            hits = hits + 1
          end
        end
      end
    end
  end
  return hits
end

local function paint(tag, side, spec, markText)
  scene.displayVitals = {}
  draws = {}
  rects = {}
  clearScreen()
  ground()
  local mon = {
    name = spec.name, status = spec.status, xp = spec.level * 100,
    level = spec.level, hp = spec.hp, maxHP = spec.maxHP,
    xpForLevel = function(_, level) return level * 100 end,
  }
  drawing = true
  scene:drawSideHud(side, mon, spec.name)
  drawing = false
  local name = findDraw(spec.name)
  local mark = findDraw(markText)
  local hp = findDraw("HP")
  local nameMatch = name and matches(spec.name, name.x, name.y) or false
  local markMatch = mark and matches(markText, mark.x, mark.y) or false
  local hpMatch = false
  local barHits = 0
  if hp then
    hpMatch = matches("HP", hp.x, hp.y)
    local seen = {}
    for _, rect in ipairs(rects) do
      for tile = 0, 1 do
        local cx = hp.x + tile * 16
        local cy = hp.y
        if hitsCell(rect.kind, rect.x, rect.y, rect.w, rect.h, cx, cy) then
          local x0 = math.max(rect.x, cx)
          local y0 = math.max(rect.y, cy)
          local x1 = math.min(rect.x + rect.w, cx + 16)
          local y1 = math.min(rect.y + rect.h, cy + 16)
          if rect.kind == "border" then
            for y = y0, y1 - 1 do
              for x = x0, x1 - 1 do
                local edge = x == rect.x or x == rect.x + rect.w - 1
                    or y == rect.y or y == rect.y + rect.h - 1
                if edge then seen[y * 400 + x] = true end
              end
            end
          else
            for y = y0, y1 - 1 do
              for x = x0, x1 - 1 do seen[y * 400 + x] = true end
            end
          end
        end
      end
    end
    for _ in pairs(seen) do barHits = barHits + 1 end
  end
  local bottom, maxX = -1, -1
  for y = 0, 239 do
    for x = 0, 399 do
      if screen.pixels[y * 400 + x] == 1 then
        if y > bottom then bottom = y end
        if x > maxX then maxX = x end
      end
    end
  end
  local function right(draw, text)
    if not draw then return 999 end
    return draw.x + (utf8.len(text) or #text) * 16
  end
  report[#report + 1] = string.format(
    "CASE %s hp_match=%d bar_hits=%d texture_hits=%d name_match=%d mark_match=%d name_right=%d mark_right=%d bottom=%d max_x=%d\n",
    tag, hpMatch and 1 or 0, barHits, textureHits(), nameMatch and 1 or 0, markMatch and 1 or 0,
    right(name, spec.name), right(mark, markText), bottom, maxX)
end

paint("squirtle", "player", {name = "SQUIRTLE", level = 9, hp = 8, maxHP = 28}, "L9")
paint("rattata", "enemy", {name = "RATTATA", level = 5, hp = 18, maxHP = 20}, "L5")
paint("charm100", "player", {name = "CHARMANDER", level = 100, hp = 39, maxHP = 39}, "L100")
paint("charm100-enemy", "enemy", {name = "CHARMANDER", level = 100, hp = 39, maxHP = 39}, "L100")
paint("charmpsn", "player", {
  name = "CHARMANDER", level = 100, hp = 20, maxHP = 39, status = "poison",
}, "PSN")

local out = assert(io.open(outPath, "w"))
out:write(table.concat(report))
out:close()
"""


if __name__ == "__main__":
    unittest.main()
