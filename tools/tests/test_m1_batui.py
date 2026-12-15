"""Battle presentation the player can see.

Route 8 cancel sends the foe and keeps the lead. The opening slide hides
the HUD. The message box is drawn after the iris stencil drops. Names and
HP use the tile font, sprites cover the platform, and the enemy ground
sits eight pixels above the player name. YES/NO comes from the canonical
rows, and a finished battle page stays in the GB font.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCENE = r"""
function import() end
function Class(name)
    local cls = {}
    cls.__index = cls
    setmetatable(cls, {__call = function(_, ...)
        local instance = setmetatable({}, cls)
        if instance.init then instance:init(...) end
        return instance
    end})
    _G[name] = cls
    return cls
end
local ops = {}
local function record(name)
    return function(...)
        ops[#ops + 1] = {name, {...}}
    end
end
playdate = { graphics = {} }
local gfx = playdate.graphics
setmetatable(gfx, {__index = function(_, key) return record(key) end})
gfx.kColorWhite, gfx.kColorBlack, gfx.kColorClear = 1, 0, 2
gfx.getSystemFont = function() return "system" end
gfx.getFont = function() return "system" end
gfx.getDrawOffset = function() return 0, 0 end
gfx.image = { new = function()
    return {
        getSize = function() return 56, 56 end,
        drawScaled = function(_, x, y) ops[#ops + 1] = {"back", {x, y}} end,
        draw = function() end,
    }
end }
GbFont = { drawTight = function(text)
    ops[#ops + 1] = {"tight", {text}}
end }
dofile("Source/battle/battleScene.lua")

function BattleScene:drawPokemonSprite(_, x, y)
    ops[#ops + 1] = {"sprite", {x, y}}
end

local function mon(name)
    return {
        name = name, species = name, status = nil, xp = 1600,
        xpForLevel = function(_, level) return level * 100 end,
    }
end
local enemy = mon("RATTATA")
local lead = mon("SQUIRTLE")
local function battle()
    return {
        enemy = enemy, player = lead, isFlashing = false, shakeTimer = 0,
        message = "", levelStats = nil, attackerSide = nil,
        presentationVitals = function(_, who)
            if who == enemy then return 5, 18, 20 end
            return 16, 40, 45
        end,
        opponentDisplayName = function() return "RATTATA" end,
        isAwaitingCommand = function() return false end,
        conditions = {
            speciesOf = function(_, who) return who.species end,
            substituteHP = function() return 0 end,
        },
    }
end
local function scene(extra)
    local value = {
        battle = battle(), displayVitals = {},
        inMoveSelect = false, playerIntroDone = true, trainerVisible = false,
        enemyShown = enemy, playerShown = lead,
        messageDialog = {isActive = false, draw = function() end},
        mainMenu = {hide = function() end}, moveMenu = {hide = function() end},
        shiftMenu = {
            isActive = true, shows = 0,
            hide = function(self) self.isActive = false end,
            show = function(self) self.shows = self.shows + 1; self.isActive = true end,
        },
    }
    if extra then
        for key, item in pairs(extra) do value[key] = item end
    end
    return setmetatable(value, BattleScene)
end

local function indexOf(kind, pred)
    for index, op in ipairs(ops) do
        if op[1] == kind and (not pred or pred(op[2])) then return index end
    end
    return -1
end

local field = scene()
field:drawBattleField()
local platform = indexOf("drawLine", function(args)
    return args[1] == 268 and args[2] == 87 and args[3] == 390 and args[4] == 87
end)
local oldPlatform = indexOf("drawLine", function(args)
    return args[2] == 93 and args[4] == 93
end)
local sprite = indexOf("sprite")
local stencil = indexOf("clearStencil")
local box = indexOf("fillRect", function(args)
    return args[1] == 0 and args[2] == 180 and args[3] == 400 and args[4] == 60
end)
local bars = {}
for _, op in ipairs(ops) do
    if op[1] == "drawRect" and (op[2][1] == 48 or op[2][1] == 248) then
        bars[#bars + 1] = op[2][1]
    end
end
local tight = {}
for _, op in ipairs(ops) do
    if op[1] == "tight" then tight[#tight + 1] = op[2][1] end
end
io.write(string.format(
    "FIELD platform=%d old=%d sprite=%d stencil=%d box=%d bars=%s tight=%s enemy_y=%s\n",
    platform, oldPlatform, sprite, stencil, box,
    table.concat(bars, ","), table.concat(tight, ","),
    tostring(ops[sprite] and ops[sprite][2][2])))

ops = {}
local slide = scene({
    enemyShown = nil, playerShown = nil, playerIntroDone = false,
    activePresentation = {kind = "silhouetteEnter", details = {}},
    presentationFrame = 0,
})
slide:drawBattleField()
local slideBars = 0
local slideOffset = -1
for _, op in ipairs(ops) do
    if op[1] == "drawRect" and (op[2][1] == 48 or op[2][1] == 248) then
        slideBars = slideBars + 1
    end
    if op[1] == "setDrawOffset" and op[2][1] and op[2][1] > 0 then
        slideOffset = op[2][1]
    end
end
io.write(string.format("SLIDE bars=%d offset=%d\n", slideBars, slideOffset))

local function cancel(shift, decline)
    local view = scene()
    view.battle.shiftChoice = shift and {incoming = enemy} or nil
    view.battle.selectionKind = "party"
    view.battle.player = lead
    function view.battle:cancelSelection()
        if not self.selectionKind then return false, "no-selection" end
        self.selectionKind = nil
        return true
    end
    function view.battle:declineShift()
        if not decline then return false end
        if not self.shiftChoice or self.selectionKind then return false end
        self.shiftChoice = nil
        self.sent = true
        return true
    end
    local ok = view:completeSelection(true)
    io.write(string.format(
        "CANCEL ok=%s sent=%s choice=%s lead=%s menu=%s shows=%d\n",
        tostring(ok), tostring(view.battle.sent), tostring(view.battle.shiftChoice),
        view.battle.player.name, tostring(view.shiftMenu.isActive), view.shiftMenu.shows))
end
cancel(true, true)
cancel(true, false)
cancel(false, true)
"""

DIALOG = r"""
function import() end
function Class(name)
    local cls = {}
    cls.__index = cls
    setmetatable(cls, {__call = function() return setmetatable({}, cls) end})
    _G[name] = cls
    return cls
end
playdate = { graphics = {
    kColorWhite = 1, kColorBlack = 0,
    getDrawOffset = function() return 0, 0 end,
    setDrawOffset = function() end,
    setColor = function() end,
    fillRect = function() end,
    getFont = function() return "system" end,
} }
TitleIdle = {
    COL = 20, ROW = 13,
    textBox = function() return {x = 0, y = 156, w = 400, h = 78} end,
    nextTile = function(_, index) return index + 1, "font", 1 end,
}
GbFont = {}
dofile("Source/ui/dialog.lua")
local drawn = {}
function GbFont.drawBox() end
function GbFont.drawString(text, col, row)
    drawn[#drawn + 1] = text .. "," .. col .. "," .. row
end
function GbFont.drawChar() end
local dialog = Dialog()
dialog.lines = {"Wild RATTATA\nappeared!"}
dialog.currentLine = 2
dialog.isActive = false
dialog.arrows = {}
dialog:draw(true)
dialog:draw()
io.write("FONT " .. table.concat(drawn, "|") .. "\n")
"""

MENU = r"""
function import() end
function Class(name)
    local cls = {}
    cls.__index = cls
    setmetatable(cls, {__call = function(_, ...)
        local instance = setmetatable({}, cls)
        if instance.init then instance:init(...) end
        return instance
    end})
    _G[name] = cls
    return cls
end
CrankScroll = function() return {reset = function() end} end
playdate = { graphics = {}, buttonJustPressed = function() return false end }
local gfx = playdate.graphics
gfx.kColorWhite, gfx.kColorBlack, gfx.kColorClear = 1, 0, 2
gfx.setColor = function() end
gfx.fillRect = function() end
gfx.drawRect = function() end
gfx.pushContext = function() end
gfx.popContext = function() end
gfx.clearClipRect = function() end
gfx.clearStencil = function() end
gfx.setImageDrawMode = function() end
gfx.setDrawOffset = function() end
gfx.getTextSize = function() return 40, 14 end
local fonts = {}
gfx.font = { new = function(path) fonts[#fonts + 1] = path; return {path = path} end }
gfx.getFont = function() return {path = "system"} end
gfx.setFont = function(font) fonts[#fonts + 1] = font.path end
local labels = {}
gfx.drawText = function(text) labels[#labels + 1] = text end
gfx.image = { new = function() return {draw = function() end} end }
TitleIdle = {
    COL = 20, ROW = 13, CURSOR = "▶",
    textBox = function(col, row, innerW, innerH)
        return {col = col, row = row, innerW = innerW, innerH = innerH, x = 0, y = 0, w = 1, h = 1}
    end,
    glyph = function() return "font", 1 end,
    nextTile = function(_, index) return index + 1, "font", 1 end,
}
DrawnText = { install = function() end }
dofile("Source/game/gbFont.lua")
local strings, chars = {}, {}
function GbFont.drawString(text, col, row)
    strings[#strings + 1] = text .. "," .. col .. "," .. row
end
function GbFont.drawChar(_, col, row)
    chars[#chars + 1] = col .. "," .. row
end
dofile("Source/ui/menu.lua")
local menu = BattleMenu()
menu:show({"YES", "NO"})
menu.selectedIndex = 2
menu:draw(300, 184, 92, 52)
menu:show({"FIGHT", "BAG"})
menu:draw(204, 184, 192, 52)
io.write("YESNO strings=" .. table.concat(strings, "|") .. " cursor=" .. table.concat(chars, "|") .. "\n")
io.write("MENU label=" .. table.concat(labels, "|") .. " font=" .. table.concat(fonts, "|") .. "\n")
"""


def run_lua(source):
    probe = tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False)
    probe.write(source)
    probe.close()
    completed = subprocess.run(
        ["lua5.4", probe.name], cwd=ROOT, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise AssertionError(completed.stderr or completed.stdout)
    return completed.stdout


class BattlePresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = run_lua(SCENE)
        cls.dialog = run_lua(DIALOG)
        cls.menu = run_lua(MENU)

    def test_shift_party_cancel_sends_the_foe_and_keeps_the_lead(self):
        lines = [line for line in self.scene.splitlines() if line.startswith("CANCEL")]
        self.assertEqual(len(lines), 3)
        sent, reopened, plain = lines
        self.assertIn("sent=true", sent)
        self.assertIn("choice=nil", sent)
        self.assertIn("lead=SQUIRTLE", sent)
        self.assertIn("menu=false", sent)
        self.assertIn("shows=0", sent)
        self.assertIn("sent=nil", reopened)
        self.assertIn("menu=true", reopened)
        self.assertIn("shows=1", reopened)
        self.assertIn("sent=nil", plain)
        self.assertIn("shows=0", plain)

    def test_opening_slide_hides_the_hud(self):
        slide = next(line for line in self.scene.splitlines() if line.startswith("SLIDE"))
        self.assertIn("bars=0", slide)
        self.assertIn("offset=288", slide)

    def test_message_box_is_drawn_after_the_iris_stencil_drops(self):
        field = next(line for line in self.scene.splitlines() if line.startswith("FIELD"))
        parts = dict(item.split("=", 1) for item in field.split()[1:])
        self.assertLess(int(parts["stencil"]), int(parts["box"]))
        self.assertGreater(int(parts["box"]), 0)

    def test_hud_uses_the_tile_font_and_keeps_the_bar_sides(self):
        field = next(line for line in self.scene.splitlines() if line.startswith("FIELD"))
        parts = dict(item.split("=", 1) for item in field.split()[1:])
        self.assertEqual(parts["bars"], "48,248")
        self.assertEqual(
            parts["tight"],
            "RATTATA,L5,HP,SQUIRTLE,L16,HP,40/45",
        )

    def test_sprites_cover_the_raised_enemy_platform(self):
        field = next(line for line in self.scene.splitlines() if line.startswith("FIELD"))
        parts = dict(item.split("=", 1) for item in field.split()[1:])
        self.assertGreater(int(parts["platform"]), 0)
        self.assertEqual(int(parts["old"]), -1)
        self.assertLess(int(parts["platform"]), int(parts["sprite"]))
        self.assertEqual(parts["enemy_y"], "14")

    def test_settled_battle_page_stays_in_the_gb_font(self):
        self.assertEqual(
            self.dialog.strip(),
            "FONT Wild RATTATA,1,14|appeared!,1,16",
        )

    def test_yes_no_uses_the_canonical_rows_and_the_menu_font(self):
        yesno = next(line for line in self.menu.splitlines() if line.startswith("YESNO"))
        menu = next(line for line in self.menu.splitlines() if line.startswith("MENU"))
        self.assertIn("strings=YES,16,8|NO,16,10", yesno)
        self.assertIn("cursor=15,10", yesno)
        self.assertIn("label=\u25b6FIGHT", menu)
        self.assertIn("/System/Fonts/Asheville-Sans-14-Bold", menu)


if __name__ == "__main__":
    unittest.main()
