#!/usr/bin/env python3
"""Glyph lookup tables and the 16x16 tile cache allocate once.

TitleIdle.glyph names 100 source tiles: the font and extra sheets plus the
one ed tile. The three sheets hold 161 tiles (font 128x64, extra 128x16,
ed 8x8). drawTight and drawCell never address the other 61.

Playdate bitmap data is 1 bit per pixel, packed (getBitmapData). Rows are
32-bit aligned, so a 16-wide image has a 4-byte stride and 64 bytes of
pixels. An image filled with kColorWhite is opaque, so it has no mask.
100 images are 6400 bytes, which is 6400/16645684 of the 16645684-byte
pool. The two glyph tables are Lua values, built once, and are not bitmaps.
"""

from tools.tests import _env as host_env

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# 100 source tiles * 16 rows * 4 bytes. The pool is MallocPoolSize.
POOL_BYTES = 16645684
TIGHT_IMAGES = 100
TIGHT_BYTES = TIGHT_IMAGES * 64

PROBE = r"""
local mode = arg[1]
local failures = {}
local function check(cond, message)
  if not cond then failures[#failures + 1] = message end
end

local images16 = 0
local sheetSamples = {}
local contextImage = nil

playdate = { graphics = {
  kColorBlack = 1,
  kColorWhite = 2,
  kColorClear = 3,
  kDrawModeCopy = 4,
  kDrawModeInverted = 5,
} }
local gfx = playdate.graphics
gfx.image = {}

function gfx.image.new(a, b)
  if type(a) == "string" then
    local name = a:match("([^/]+)$") or a
    return {
      sample = function(_, x, y)
        sheetSamples[#sheetSamples + 1] = name .. ":" .. x .. ":" .. y
        return gfx.kColorWhite
      end,
      draw = function() end,
    }
  end
  if a == 16 and b == 16 then images16 = images16 + 1 end
  return { draw = function() end, sample = function() return gfx.kColorWhite end }
end

function gfx.pushContext(image)
  if image and image.sealed then error("drew into a cached image") end
  contextImage = image
end

function gfx.popContext()
  if contextImage then contextImage.sealed = true end
  contextImage = nil
end

function gfx.setColor() end
function gfx.drawPixel() end
function gfx.setDrawOffset() end
function gfx.getDrawOffset() return 0, 0 end
function gfx.clearClipRect() end
function gfx.getClipRect() return 0, 0, 0, 0 end
function gfx.clearStencil() end
function gfx.setImageDrawMode() end
function gfx.getImageDrawMode() return gfx.kDrawModeCopy end
function gfx.fillRect() end
function gfx.drawText() end
function gfx.getTextSize(text) return #tostring(text) * 8, 16 end

function import(name)
  if name == "game/titleIdle" then
    dofile("Source/game/titleIdle.lua")
  elseif name == "game/drawnText" then
    DrawnText = { install = function() end }
  else
    error("unexpected import " .. tostring(name))
  end
end

dofile("Source/game/gbFont.lua")

local function tableUpvalues(fn)
  local found = {}
  local index = 1
  while true do
    local name, value = debug.getupvalue(fn, index)
    if not name then break end
    if type(value) == "table" and name ~= "_ENV" then found[#found + 1] = name end
    index = index + 1
  end
  return found
end

local function sameUpvalues(fn)
  local first = {}
  local index = 1
  while true do
    local name, value = debug.getupvalue(fn, index)
    if not name then break end
    if type(value) == "table" and name ~= "_ENV" then first[#first + 1] = value end
    index = index + 1
  end
  TitleIdle.glyph("A")
  index = 1
  local slot = 0
  while true do
    local name, value = debug.getupvalue(fn, index)
    if not name then break end
    if type(value) == "table" and name ~= "_ENV" then
      slot = slot + 1
      if first[slot] ~= value then return false, #first end
    end
    index = index + 1
  end
  return slot == #first, #first
end

if mode == "alloc" then
  local names = tableUpvalues(TitleIdle.glyph)
  local stable, count = sameUpvalues(TitleIdle.glyph)
  check(count == 2, "glyph table upvalues " .. count .. " names=" .. table.concat(names, ","))
  check(stable, "glyph rebuilt a lookup table")
  local chars = {
    "A", "z", "7", " ", "é", "¥", ":", "'", "?", "PK", "MN", "ED", "'s", "┌",
  }
  collectgarbage("collect")
  collectgarbage("stop")
  for _, char in ipairs(chars) do TitleIdle.glyph(char) end
  local before = collectgarbage("count")
  for _ = 1, 40 do
    for _, char in ipairs(chars) do TitleIdle.glyph(char) end
  end
  local heapKb = collectgarbage("count") - before
  collectgarbage("restart")
  check(heapKb < 0.05, string.format("glyph allocated %.3f KiB", heapKb))

  images16 = 0
  GbFont.drawCell("A", 0, 0)
  GbFont.drawTight("AA", 0, 0)
  check(images16 == 1, "A allocated " .. images16 .. " images")
  local sentence = "WILD MAGIKARP appeared!"
  GbFont.drawTight(sentence, 8, 16)
  GbFont.drawCell("PK", 0, 0)
  GbFont.drawCell("MN", 16, 0)
  GbFont.drawCell("ED", 32, 0)
  GbFont.drawMoneyLine("¥1234", 0, 40)
  local afterFirst = images16
  GbFont.drawTight(sentence, 8, 16)
  GbFont.drawCell("PK", 0, 0)
  GbFont.drawCell("MN", 16, 0)
  GbFont.drawCell("ED", 32, 0)
  GbFont.drawMoneyLine("¥1234", 0, 40)
  GbFont.drawString("CHARIZARD's", 1, 1)
  GbFont.drawString("CHARIZARD's", 1, 1)
  check(images16 == afterFirst, "second draw allocated " .. (images16 - afterFirst) .. " images")
  print(string.format("heap_kb=%.4f images=%d", heapKb, images16))
elseif mode == "bound" then
  local expected = {}
  local function expect(sheet, index, columns)
    local sx = (index % columns) * 8
    local sy = math.floor(index / columns) * 8
    expected[sheet .. ":" .. sx .. ":" .. sy] = true
  end
  local function drawCellChar(char)
    local sheet, index = TitleIdle.glyph(char)
    expect(sheet, index, sheet == "ed" and 1 or 16)
    GbFont.drawCell(char, 0, 0)
  end
  images16 = 0
  for byte = 0, 255 do drawCellChar(string.char(byte)) end
  local specials = {
    " ", "┌", "─", "┐", "│", "└", "┘",
    "▶", "▷", "▼", "é", "¥", ":", ";", "[", "]", "-", ".",
    "'", "?", "!", "(", ")", "♂", "×", "/", ",", "♀",
    "PK", "MN", "ED",
    "'d", "'l", "'s", "'t", "'v", "'r", "'m",
  }
  for _, char in ipairs(specials) do drawCellChar(char) end
  local tight = table.concat({
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "abcdefghijklmnopqrstuvwxyz",
    "0123456789",
    " 'd'l's't'v'r'm",
    "é¥:;-.?',!()[]/",
    "▶▷▼♂×♀┌─┐│└┘",
  })
  local cursor, index = 1, 1
  while index <= #tight do
    local nextIndex, sheet, glyph = TitleIdle.nextTile(tight, index)
    expect(sheet, glyph, 16)
    index = nextIndex
  end
  GbFont.drawTight(tight, 0, 0)
  local distinct = 0
  for _ in pairs(expected) do distinct = distinct + 1 end
  local first = images16
  GbFont.drawTight(tight, 0, 0)
  for _, char in ipairs(specials) do GbFont.drawCell(char, 0, 0) end
  check(distinct == 100, "closed set is " .. distinct .. ", expected 100")
  check(first == distinct, "cache holds " .. first .. " images for " .. distinct .. " tiles")
  check(first <= 100, "cache grew past 100")
  check(images16 == first, "second pass allocated " .. (images16 - first))
  print(string.format(
    "images=%d distinct=%d bytes=%d pool=%d",
    first, distinct, distinct * 64, 16645684))
elseif mode == "ed" then
  local function span()
    local minX, minY, maxX, maxY = 999, 999, -1, -1
    local sheet = nil
    for _, row in ipairs(sheetSamples) do
      local name, x, y = row:match("^(%w+):(%d+):(%d+)$")
      x, y = tonumber(x), tonumber(y)
      sheet = name
      if x < minX then minX = x end
      if y < minY then minY = y end
      if x > maxX then maxX = x end
      if y > maxY then maxY = y end
    end
    return sheet, minX, minY, maxX, maxY
  end
  sheetSamples = {}
  GbFont.drawCell("ED", 0, 0)
  local sheet, minX, minY, maxX, maxY = span()
  check(sheet == "ed" and minX == 0 and minY == 0 and maxX == 7 and maxY == 7,
    string.format("ED origin %s %s,%s..%s,%s", tostring(sheet), minX, minY, maxX, maxY))
  local original = TitleIdle.glyph
  TitleIdle.glyph = function(char)
    if char == "QZ" then return "ed", 16 end
    return original(char)
  end
  sheetSamples = {}
  GbFont.drawCell("QZ", 0, 0)
  sheet, minX, minY, maxX, maxY = span()
  check(sheet == "ed" and minX == 0 and maxX == 7 and minY == 128 and maxY == 135,
    string.format("ED column %s %s,%s..%s,%s", tostring(sheet), minX, minY, maxX, maxY))
  print(string.format("ed %s,%s..%s,%s", minX, minY, maxX, maxY))
else
  error("unknown mode " .. tostring(mode))
end

if #failures > 0 then
  io.stderr:write(table.concat(failures, "\n") .. "\n")
  os.exit(1)
end
print(mode .. "-ok")
"""

PROBE = PROBE.replace("TIGHT_BYTES_PLACEHOLDER", str(TIGHT_BYTES))


def run_probe(mode):
    probe = host_env.scratch_file("glyph_cache_probe.lua")
    probe.write_text(PROBE)
    return subprocess.run(
        [host_env.lua_binary(), str(probe), mode],
        cwd=ROOT, capture_output=True, text=True)


class GlyphCacheTests(unittest.TestCase):
    def test_second_draw_creates_no_images_or_glyph_tables(self):
        completed = run_probe("alloc")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("alloc-ok", completed.stdout)

    def test_cache_upper_bound_is_one_image_per_source_tile(self):
        completed = run_probe("bound")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("bound-ok", completed.stdout)
        self.assertIn("images=100", completed.stdout)
        self.assertIn("bytes=%d" % TIGHT_BYTES, completed.stdout)
        self.assertIn("pool=%d" % POOL_BYTES, completed.stdout)
        self.assertEqual(TIGHT_BYTES * POOL_BYTES > 0, True)

    def test_draw_cell_ed_sheet_stays_one_column(self):
        completed = run_probe("ed")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("ed-ok", completed.stdout)


if __name__ == "__main__":
    unittest.main()
