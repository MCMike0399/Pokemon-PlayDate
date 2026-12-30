-- Host checks for the PC and Pokédex UI. No Simulator.
local root = arg[1]
local mode = arg[2]
assert(root and root ~= "", "usage: lua pc_dex_ui_host.lua <repo> <oak|bill|item|dex|bands>")
assert(mode and mode ~= "", "mode required")

playdate = {
    graphics = {
        font = { new = function() return { getHeight = function() return 16 end } end },
        kColorWhite = 1,
        kColorBlack = 0,
        kDrawModeCopy = 0,
        sprite = { addDirtyRect = function() end },
    },
    getCrankChange = function() return 0 end,
    buttonJustPressed = function() return false end,
    kButtonA = 1, kButtonB = 2, kButtonUp = 3, kButtonDown = 4,
    kButtonLeft = 5, kButtonRight = 6,
}

local gfx = playdate.graphics
function gfx.pushContext() end
function gfx.popContext() end
function gfx.setFont() end
function gfx.getFont() end
function gfx.setDrawOffset() end
function gfx.getDrawOffset() return 0, 0 end
function gfx.clear() end
function gfx.setColor() end
function gfx.setLineWidth() end
function gfx.fillRect() end
function gfx.drawRect() end
function gfx.drawText() end
function gfx.drawTextInRect() end
function gfx.drawLine() end
function gfx.fillCircleAtPoint() end
function gfx.clearClipRect() end
function gfx.clearStencil() end
function gfx.setImageDrawMode() end
function gfx.getTextSize() return 8, 16 end

local function loadPlaydate(path)
    local handle = assert(io.open(path, "r"))
    local source = assert(handle:read("a"))
    handle:close()
    source = source:gsub("%s*<const>", "")
    source = source:gsub("([%w_%.]+)%s*([%+%-])=%s*", "%1 = %1 %2 ")
    return assert(load(source, "@" .. path))
end

loadPlaydate(root .. "/Source/lib/oop.lua")()
loadPlaydate(root .. "/Source/lib/statemachine.lua")()

Class("CrankScroll")
function CrankScroll:init() self.remainder = 0 end
function CrankScroll:reset() self.remainder = 0 end
function CrankScroll:move(index, count)
    if count < 1 then return index end
    return index
end

Class("BattleMenu")
function BattleMenu:init()
    self.options = {}
    self.selectedIndex = 1
    self.isActive = false
    self.crank = CrankScroll()
end
function BattleMenu:show(options, onSelect, onCancel)
    self.options = options
    self.onSelect = onSelect
    self.onCancel = onCancel
    self.isActive = true
    self.selectedIndex = 1
end
function BattleMenu:hide()
    self.isActive = false
    self.onSelect = nil
    self.onCancel = nil
end

zoneRegistry = { reds_house_2f = { name = "reds_house_2f" } }
currentZone = zoneRegistry.reds_house_2f
ItemData = { definitions = { potion = { name = "POTION" } } }
Party = { _primitive = function(value) return value end }
Storage = { BOX_COUNT = 12 }
KantoAudio = { cries = {}, sfx = {} }
function KantoAudio.playCry(species) KantoAudio.cries[#KantoAudio.cries + 1] = species end
function KantoAudio.playSFX(name) KantoAudio.sfx[#KantoAudio.sfx + 1] = name end

local imported = {}
function import(name)
    if imported[name] then return end
    imported[name] = true
    if name == "data/pokedexData" then
        loadPlaydate(root .. "/Source/data/pokedexData.lua")()
    end
end

loadPlaydate(root .. "/Source/game/pcState.lua")()
loadPlaydate(root .. "/Source/game/itemPCState.lua")()
loadPlaydate(root .. "/Source/game/pokedexState.lua")()

local function eq(actual, expected, label)
    if actual ~= expected then
        error(label .. ": " .. tostring(actual) .. " ~= " .. tostring(expected), 2)
    end
end

local function contains(text, needle, label)
    if not text or not string.find(text, needle, 1, true) then
        error(label .. ": missing " .. needle .. " in " .. tostring(text), 2)
    end
end

local function press(state, ...)
    for _, button in ipairs({ ... }) do state:handleButton(button) end
end

local dex = { seen = {}, owned = {} }
local quest = {}
local partyMons = {}
local boxMons = {}
local activeBox = 1
local depositResult = { true }
local withdrawResult = { true }
local releaseResult = { true }

local function mon(name, species)
    return { name = name, species = species or "pidgey", level = 4, hp = 10, maxHP = 10 }
end

local session = { lastOperation = "withdraw", bagEmpty = false, pcEmpty = false, full = false, bagFull = false, important = false }
function session:flags() return { quest = quest } end
function session:title() return { playerName = "RED" } end
function session:pokedex() return dex end
function session:dexFlags(species)
    return dex.seen[species] == true, dex.owned[species] == true
end
function session:storage()
    return {
        activeBox = function() return activeBox end,
        count = function(_, box) if box and box ~= activeBox then return 0 end return #boxMons end,
        get = function(_, index) return boxMons[index] end,
        deposit = function() return depositResult[1], depositResult[2] end,
        withdraw = function() return withdrawResult[1], withdrawResult[2] end,
        release = function() return releaseResult[1], releaseResult[2] end,
    }
end
function session:party()
    return {
        count = function() return #partyMons end,
        get = function(_, index) return partyMons[index] end,
    }
end
function session:inventory()
    return { slots = function()
        if session.bagEmpty then return {} end
        return { { id = "potion", quantity = 2 } }
    end }
end
function session:itemStorage()
    return {
        count = function() return session.pcEmpty and 0 or 1 end,
        slots = function()
            if session.pcEmpty then return {} end
            return { { id = "potion", quantity = 2 } }
        end,
    }
end
function session:selectPCItem(operation)
    session.lastOperation = operation
    if session.important then return nil, "important-item" end
    return { id = "req" }, { id = "potion", quantity = 2, keyItem = false }
end
function session:resolvePCItem()
    if session.lastOperation == "deposit" and session.full then return false, "pc-full" end
    if session.lastOperation == "withdraw" and session.bagFull then return false, "bag-full" end
    return true, { operation = session.lastOperation, id = "potion" }
end

currentZone = zoneRegistry.reds_house_2f
local player = {
    gridX = 7, gridY = 3, facing = "up",
    isMoving = false, isJumping = false, pendingEdgeDoor = false,
    pendingConnection = false, stepJustFinished = false,
}

local function world()
    local game = { session = session, player = player }
    local machine = StateMachine()
    game.machine = machine
    local sub = { getCurrent = function() return "explore" end }
    machine:register("overworld", { sub = sub })
    machine:register("pc", PCState(game))
    machine:register("itemPC", ItemPCState(game))
    machine:register("pokedex", PokedexState(game))
    machine:change("overworld")
    return game, machine
end

local function fillDex(ownedCount, seenCount)
    dex.seen, dex.owned = {}, {}
    seenCount = seenCount or ownedCount
    for index = 1, math.max(ownedCount, seenCount) do
        local key = "species" .. index
        if index <= seenCount then dex.seen[key] = true end
        if index <= ownedCount then dex.owned[key] = true end
    end
end

if mode == "bands" then
    local expect = {
        { 0, "lots to do" }, { 9, "lots to do" },
        { 10, "right track! \nGet a FLASH HM" }, { 19, "right track! \nGet a FLASH HM" },
        { 20, "more POKEMON" }, { 30, "ITEMFINDER" },
        { 40, "when you get 50" }, { 49, "when you get 50" },
        { 50, "least 50 species" }, { 59, "least 50 species" },
        { 60, "geting" }, { 70, "marine POKEMON" },
        { 80, "collect things" }, { 90, "difficult to do" }, { 99, "difficult to do" },
        { 100, "least 100 species" }, { 109, "least 100 species" },
        { 110, "evolved forms" }, { 120, "Trade" },
        { 130, "real pro" }, { 140, "authority" }, { 149, "authority" },
        { 150, "entirely complete" }, { 151, "entirely complete" },
    }
    for _, row in ipairs(expect) do
        contains(PCState.ratingParagraph(row[1]), row[2], "owned " .. row[1])
    end
    local message = PCState.ratingMessage(12, 0)
    contains(message, "POKEDEX comp-\nletion is:", "completion header")
    contains(message, " 12 POKEMON seen", "seen count")
    contains(message, "  0 POKEMON owned", "owned count")
    contains(message, "PROF.OAK's\nRating:", "rating header")
    contains(message, "lots to do", "zero rating")
    eq(PCState.billAccess(true):find("BILL's", 1, true) ~= nil, true, "bill access names BILL")
    contains(PCState.billAccess(false), "someone's", "unmet bill")
    contains(PCState.billAccess(true), "Accessed POKEMON\nStorage System.", "storage system")
    eq(PCState.monStored("PIDGEY", 3), "PIDGEY was\nstored in Box 3.", "stored sentence")
    eq(PCState.monTaken("PIDGEY"), "PIDGEY is\ntaken out.\nGot PIDGEY.", "withdraw sentence")
    eq(PCState.monReleased("PIDGEY"), "PIDGEY was\nreleased outside.\nBye PIDGEY!", "release sentence")
    eq(PCState.releaseConfirm("PIDGEY"), "Once released,\nPIDGEY is\ngone forever. OK?", "release confirm")
    eq(PCState.oakAccessText(), "Accessed PROF.\nOAK's PC.\n\nAccessed POKEDEX\nRating System.", "oak access")
    eq(PCState.oakQuestion(), "Want to get your\nPOKEDEX rated?", "oak question")
    eq(PCState.oakClosedText(), "Closed link to\nPROF.OAK's PC.", "oak close")
    print("pc-dex-ui bands ok")
    return
end

if mode == "oak" then
    quest.EVENT_GOT_POKEDEX = true
    quest.EVENT_MET_BILL = true
    fillDex(0, 0)
    local game, machine = world()
    machine:push("pc")
    local pc = machine:get("pc")
    eq(pc.menu.options[2], "RED'S PC", "player pc label")
    eq(pc.menu.options[3], "PROF.OAK'S PC", "oak menu label")
    press(pc, "down", "down", "a")
    eq(pc.phase, "oak-access", "oak opens the rating link")
    eq(pc:prompt(), PCState.oakAccessText(), "oak access text")
    local beforeSeen, beforeOwned = PCState.countDex(dex)
    press(pc, "a")
    eq(pc.phase, "oak-ask", "rating question")
    eq(pc.menu.options[1], "YES", "yes")
    eq(pc.menu.options[2], "NO", "no")
    eq(pc.menu.selectedIndex, 1, "yes is the default")
    press(pc, "down", "a")
    eq(pc.phase, "oak-closed", "no closes the link")
    eq(pc:prompt(), PCState.oakClosedText(), "closed link text")
    eq(PCState.countDex(dex), beforeSeen, "rating does not change seen")
    press(pc, "a")
    eq(pc.phase, "top", "close returns to the pc menu")
    press(pc, "down", "down", "a", "a", "a")
    eq(pc.phase, "oak-rating", "yes shows the rating")
    contains(pc:prompt(), "  0 POKEMON owned", "empty owned count")
    contains(pc:prompt(), "lots to do", "empty rating")
    eq(PCState.countDex(dex), beforeSeen, "yes leaves the dex unchanged")
    press(pc, "a", "a")
    eq(pc.phase, "top", "rating returns to the menu")
    fillDex(10, 12)
    press(pc, "down", "down", "a", "a", "a")
    contains(pc:prompt(), " 10 POKEMON owned", "ten owned")
    contains(pc:prompt(), " 12 POKEMON seen", "twelve seen")
    contains(pc:prompt(), "right track! \nGet a FLASH HM", "ten owned uses the second band")
    print("pc-dex-ui oak ok")
    return
end

if mode == "bill" then
    local function boot()
        partyMons, boxMons = {}, {}
        depositResult[1], depositResult[2] = true, nil
        withdrawResult[1], withdrawResult[2] = true, nil
        releaseResult[1], releaseResult[2] = true, nil
        local _, machine = world()
        machine:push("pc")
        return machine:get("pc")
    end
    quest.EVENT_MET_BILL = nil
    quest.EVENT_GOT_POKEDEX = nil
    local pc = boot()
    eq(pc.menu.options[1], "SOMEONE'S PC", "before bill")
    eq(pc.menu.options[3], "LOG OFF", "oak is hidden without the dex")
    press(pc, "a")
    eq(pc.phase, "storage", "someone storage")
    contains(pc:prompt(), "someone's", "someone access")
    contains(pc:prompt(), "Storage System.", "storage system line")
    contains(pc:prompt(), "What?", "bill menu asks what")
    quest.EVENT_MET_BILL = true
    pc = boot()
    eq(pc.menu.options[1], "BILL'S PC", "after bill")
    press(pc, "a")
    contains(pc:prompt(), "Accessed BILL's\nPC.", "bill access")
    partyMons[1] = mon("PIDGEY")
    depositResult[1], depositResult[2] = false, "box-full"
    press(pc, "down", "a", "a", "a")
    eq(pc.phase, "result", "full box stays on the result")
    eq(pc.result.reason, "box-full", "full box reason")
    eq(pc:prompt(), "Oops! This Box is\nfull of POKEMON.", "full box text")
    pc = boot()
    quest.EVENT_MET_BILL = true
    partyMons[1] = mon("PIDGEY")
    depositResult[1], depositResult[2] = false, "last-member"
    press(pc, "a", "down", "a", "a", "a")
    eq(pc:prompt(), "You can't deposit\nthe last POKEMON!", "last member text")
    pc = boot()
    quest.EVENT_MET_BILL = true
    partyMons[1] = mon("PIDGEY")
    press(pc, "a", "down", "a", "a", "a")
    eq(pc.result.ok, true, "deposit succeeds")
    eq(pc:prompt(), "PIDGEY was\nstored in Box 1.", "deposit text")
    pc = boot()
    quest.EVENT_MET_BILL = true
    boxMons[1] = mon("SPEAROW")
    withdrawResult[1], withdrawResult[2] = false, "party-full"
    press(pc, "a", "a", "a", "a")
    eq(pc:prompt(), "You can't take\nany more POKEMON.\n\nDeposit POKEMON\nfirst.", "party full text")
    pc = boot()
    quest.EVENT_MET_BILL = true
    boxMons[1] = mon("SPEAROW")
    press(pc, "a", "a", "a", "a")
    eq(pc:prompt(), "SPEAROW is\ntaken out.\nGot SPEAROW.", "withdraw text")
    pc = boot()
    quest.EVENT_MET_BILL = true
    boxMons[1] = mon("SPEAROW")
    press(pc, "a", "down", "down", "a", "a")
    eq(pc.phase, "release-confirm", "release asks")
    eq(pc.menu.selectedIndex, 2, "release defaults to no")
    eq(pc:prompt(), "Once released,\nSPEAROW is\ngone forever. OK?", "release question")
    press(pc, "up", "a")
    eq(pc:prompt(), "SPEAROW was\nreleased outside.\nBye SPEAROW!", "release text")
    pc = boot()
    quest.EVENT_MET_BILL = true
    press(pc, "a", "a")
    eq(pc:prompt(), "What? There are\nno POKEMON here!", "empty box")
    print("pc-dex-ui bill ok")
    return
end

if mode == "item" then
    local function openFromPC()
        session.bagEmpty, session.pcEmpty = false, false
        session.full, session.bagFull, session.important = false, false, false
        quest.EVENT_MET_BILL = true
        local _, machine = world()
        machine:push("pc")
        press(machine:get("pc"), "down", "a")
        return machine:get("itemPC")
    end
    local item = openFromPC()
    contains(item:prompt(), "Accessed my PC.", "my pc")
    contains(item:prompt(), "Accessed Item\nStorage System.", "item storage")
    contains(item:prompt(), "What do you want\nto do?", "item menu question")
    press(item, "a", "a", "a")
    eq(item.phase, "message", "withdraw result")
    eq(item:prompt(), "Withdrew\nPOTION.", "withdraw item")
    item = openFromPC()
    session.bagFull = true
    press(item, "a", "a", "a")
    eq(item:prompt(), "You can't carry\nany more items.", "bag full")
    item = openFromPC()
    press(item, "down", "a", "a", "a")
    eq(item:prompt(), "POTION was\nstored via PC.", "deposit item")
    item = openFromPC()
    session.full = true
    press(item, "down", "a", "a", "a")
    eq(item:prompt(), "No room left to\nstore items.", "pc full")
    item = openFromPC()
    press(item, "down", "down", "a", "a", "a")
    eq(item.phase, "confirm", "toss confirms")
    eq(item:prompt(), "Is it OK to toss\nPOTION?", "toss question")
    press(item, "a")
    eq(item:prompt(), "Threw away\nPOTION.", "tossed item")
    item = openFromPC()
    session.pcEmpty = true
    press(item, "a")
    eq(item:prompt(), "There is nothing\nstored.", "empty pc")
    item = openFromPC()
    session.bagEmpty = true
    press(item, "down", "a")
    eq(item:prompt(), "You have nothing\nto deposit.", "empty bag")
    item = openFromPC()
    session.important = true
    press(item, "down", "down", "a", "a")
    eq(item:prompt(), "That's too impor-\ntant to toss!", "key item")
    local _, machine = world()
    machine:push("itemPC")
    item = machine:get("itemPC")
    contains(item:prompt(), "RED turned on\nthe PC.", "bedroom power on")
    contains(item:prompt(), "What do you want\nto do?", "bedroom menu")
    print("pc-dex-ui item ok")
    return
end

if mode == "dex" then
    local game, machine = world()
    dex.seen.bulbasaur = true
    dex.owned.bulbasaur = true
    dex.seen.pikachu = true
    dex.owned.pikachu = true
    machine:push("pokedex")
    local ui = machine:get("pokedex")
    eq(ui:listCount(), 25, "list runs through the highest seen dex number")
    eq(ui:entryView().name, "BULBASAUR", "first seen name")
    eq(ui:getSnapshot().visibleBottom - ui:getSnapshot().visibleTop + 1 <= 7, true, "seven-row window")
    press(ui, "down")
    eq(ui:entryView().name, "----------", "unseen list rows stay dashed")
    eq(ui.phase, "list", "down stays on the list")
    press(ui, "a")
    eq(ui.phase, "list", "unseen A does not open the side menu")
    press(ui, "left")
    eq(ui.selected, 1, "page up clamps")
    press(ui, "right")
    eq(ui.selected, 8, "right pages seven")
    press(ui, "right", "right", "right")
    eq(ui.selected, 25, "page down clamps at the highest seen")
    local top, bottom = ui:visibleRange()
    eq(bottom, 25, "window ends on the last seen row")
    eq(bottom - top + 1, 7, "last page is seven rows")
    press(ui, "a")
    eq(ui.phase, "side", "seen A opens the side menu")
    local snap = ui:getSnapshot()
    eq(snap.sideMenu[1], "DATA", "data")
    eq(snap.sideMenu[2], "CRY", "cry")
    eq(snap.sideMenu[3], "AREA", "area")
    eq(snap.sideMenu[4], "QUIT", "quit")
    eq(snap.side, 1, "cursor starts on data")
    press(ui, "a")
    eq(ui.phase, "entry", "data opens the entry")
    eq(ui:entryView().owned, true, "owned entry")
    press(ui, "b")
    eq(ui.phase, "list", "entry returns to the list")
    press(ui, "a", "down", "a")
    eq(ui.phase, "side", "cry stays on the side menu")
    eq(KantoAudio.cries[#KantoAudio.cries], "pikachu", "cry plays the shown species")
    press(ui, "down", "a")
    eq(ui.phase, "area", "area page")
    eq(ui:getSnapshot().area, "PIKACHU's NEST", "nest title")
    eq(ui:getSnapshot().areaBody, "AREA UNKNOWN", "no nest table yet")
    press(ui, "b")
    eq(ui.phase, "list", "area returns to the list")
    press(ui, "a", "down", "down", "down", "a")
    eq(ui.phase, "closed", "quit leaves the dex")
    eq(machine:current(), machine:get("overworld"), "quit pops to the field")
    machine:push("pokedex")
    ui = machine:get("pokedex")
    assert(ui:move(8), "contract page step still accepts eight")
    eq(ui.selected, 9, "the eight-step contract moves independently of the seven-row page")
    machine:pop()
    dex.seen = { bulbasaur = true, ivysaur = true, venusaur = true }
    dex.owned = { bulbasaur = true }
    machine:push("pokedex")
    ui = machine:get("pokedex")
    assert(ui:page(7), "page accepts a seven-row step")
    eq(ui.selected, 3, "paging clamps to the highest seen row")
    assert(ui:move(8), "the contract step still walks the full 151")
    eq(ui.selected, 11, "contract movement is not limited by the seen list")
    print("pc-dex-ui dex ok")
    return
end

error("unknown mode " .. mode)
