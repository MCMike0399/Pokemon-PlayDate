-- Pending move choices as a native overlay. Pokemon owns durable choices;
-- this state owns only menus/messages and an explicit learning session.
local gfx <const> = playdate.graphics
Class("LearningState"):extends(State)

function LearningState:init(game)
    LearningState.super.init(self, "learning")
    self.game = game
    self.menu = BattleMenu()
    self.dialog = Dialog()
    self.phase = "closed"
    self.active = false
    self.visit = 0
    self.viewGeneration = 0
end

-- Called by the session owner after the world/battle return is established.
-- An interrupted session leaves unresolved choices on the Pokemon.
local function openingOptions(options)
    if options == nil then return {} end
    assert(type(options) == "table", "learning options must be an object")
    for key in pairs(options) do assert(key == "waitForRelease", "unknown learning option") end
    assert(options.waitForRelease == nil or type(options.waitForRelease) == "boolean", "invalid learning input gate")
    return options
end

function LearningState.open(game, pokemon, onComplete, options)
    options = openingOptions(options)
    local state = game.machine:get("learning")
    assert(state, "LearningState must be registered before offering learning")
    if state.active then
        assert(state.pokemon == pokemon, "Another Pokemon owns the learning session")
        return true
    end
    if not pokemon or #pokemon:getPendingMoveChoices() == 0 then return false end
    game.machine:push("learning", pokemon, onComplete, options)
    return true
end

-- Machine teaching is an explicit typed request from a current field Bag visit.
-- It never becomes a durable level/evolution choice or a free-form resolver.
function LearningState.openTeaching(game,request,onComplete)
    if type(request)~="table" or type(request.is)~="function" or not request:is("TeachingRequest") then return false,"invalid-request" end
    local bag=game.machine:get("bag")
    if not bag or game.machine:current()~=bag or not bag.active or bag.session~=game.session
        or bag.options.trySelect or bag.options.mode=="held" then return false,"field-bag-required" end
    local state=game.machine:get("learning")
    if state.active or request:getSnapshot().status~="prepared" then return false,"not-prepared" end
    game.machine:push("learning",request,onComplete,{waitForRelease=true})
    return true
end

-- Old UI callbacks become inert after exit or reentry.
function LearningState:guard(callback)
    local visit, generation = self.visit, self.viewGeneration
    return function(...)
        if self.active and self.visit == visit and self.viewGeneration == generation then return callback(...) end
    end
end

function LearningState:enter(pokemon, onComplete, options)
    options = openingOptions(options)
    local teaching=pokemon and pokemon:is("TeachingRequest") and pokemon
    if teaching then pokemon=Teaching.pokemon(teaching) end
    assert(pokemon and pokemon:is("Pokemon"), "LearningState requires a Pokemon or teaching request")
    self.teaching,self.teachingSession=teaching,teaching and self.game.session or nil
    self.visit = self.visit + 1
    self.active = true
    self.waitForRelease = options.waitForRelease == true
    self.pokemon = pokemon
    self.onComplete = onComplete
    self.results = {}
    self.requestedAdvance = false
    self.requestedClose = nil
    self.slot = nil
    self:nextChoice()
end

function LearningState:exit()
    if self.teaching then Teaching.cancel(self.teaching) end
    self.teaching,self.teachingSession=nil,nil
    self.active = false
    self.waitForRelease = false
    self.visit = self.visit + 1
    self.menu:hide()
    self.menu.onSelect, self.menu.onCancel = nil, nil
    self.dialog.isActive, self.dialog.onComplete = false, nil
    self.pokemon, self.onComplete, self.choiceId, self.pendingMove = nil, nil, nil, nil
    self.requestedAdvance, self.requestedClose = false, nil
    self.phase = "closed"
    -- Screen-coordinate invalidation: the world uses dirty sprite rendering.
    -- Force the departing menu/dialog area to be redrawn on return.
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
end

function LearningState:message(lines, kind)
    self.viewGeneration = self.viewGeneration + 1
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
    self.phase = "message"
    self.messageKind = kind
    self.menu:hide()
    -- PromptText, Paragraph and _ContText place ▼. DoneText does not.
    -- A caller that already picked an ending (the poof pages) keeps it.
    local spoken = {}
    for index, line in ipairs(lines) do
        if type(line) == "table" then
            spoken[index] = line
        else
            local ending = "prompt"
            if kind == "declined" and index < #lines then ending = "cont" end
            if kind == "learned" and index < #lines then ending = "para" end
            spoken[index] = { text = line, ending = ending }
        end
    end
    self.dialog:show(spoken, self:guard(function() self.requestedAdvance = true end))
end

function LearningState:resolveChoice(decision,slot)
    if not self.teaching then return self.pokemon:resolveMoveChoice(self.choiceId,decision,slot) end
    local ok,result
    if self.game.session~=self.teachingSession then ok,result=false,"stale-session"
    else ok,result=Teaching.complete(self.teaching,decision,slot) end
    if ok then return result end
    Teaching.cancel(self.teaching)
    return {kind="failed",move=self.pendingMove,reason=result}
end

function LearningState:nextChoice()
    self.viewGeneration = self.viewGeneration + 1
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
    self.dialog.isActive, self.dialog.onComplete = false, nil
    self.requestedAdvance = false
    if self.teaching then
        local preview=self.teaching:getSnapshot()
        if preview.status~="prepared" then self.phase="idle";self.requestedClose="complete";return end
        self.choiceId,self.pendingMove=0,preview.move
        if #self.pokemon.moves<4 then
            local result=self:resolveChoice("learn")
            self.results[#self.results+1]=result
            self:message({result.kind=="failed" and "That machine could not be used."
                or self.pokemon.name.." learned\n"..moveData[self.pendingMove].name.."!"},result.kind)
        else self:showAsk() end
        return
    end
    while true do
        local choice = self.pokemon:getPendingMoveChoices()[1]
        if not choice then
            self.phase = "idle"
            self.requestedClose = "complete"
            return
        end
        self.choiceId, self.pendingMove = choice.id, choice.move
        if self.pokemon:hasMove(choice.move) then
            self.results[#self.results + 1] = self.pokemon:resolveMoveChoice(choice.id, "learn")
        elseif #self.pokemon.moves < 4 then
            self.results[#self.results + 1] = self.pokemon:resolveMoveChoice(choice.id, "learn")
            -- data/text/text_4.asm _LearnedMove1Text: the name and " learned"
            -- fill the first row, and `line` puts the move and "!" on the second.
            self:message({self.pokemon.name .. " learned\n" .. moveData[choice.move].name .. "!"}, "learned")
            return
        else
            self:showAsk()
            return
        end
    end
end

function LearningState:showAsk()
    self.viewGeneration = self.viewGeneration + 1
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
    self.phase = "ask"
    self.messageKind = nil
    self.slot = nil
    local name = moveData[self.pendingMove].name
    local mon = self.pokemon.name
    -- data/text/text_4.asm _TryingToLearnText. YES is menu item 0:
    -- TryingToLearn does `rra` / `ret c`, so item 0 continues into the
    -- forget list and item 1 (NO) returns carry to AbandonLearning.
    self.prompt = mon .. " is\ntrying to learn\n" .. name
        .. "!\n\nBut, " .. mon .. "\ncan't learn more\nthan 4 moves!\n\nDelete an older\nmove to make room\nfor " .. name .. "?"
    -- pokered PlaceString uses a two-line box. <CONT> waits and scrolls,
    -- <PARA> waits and clears, and TryingToLearn opens YES/NO only after
    -- PrintText returns on the last page. The full prompt stays in
    -- self.prompt so the existing contract can still read every sentence.
    -- The box draws one page. The menu stays inactive until that last page,
    -- and a mash cannot turn a page that has not been up for 10 frames.
    self.askPages = {
        mon .. " is\ntrying to learn",
        "trying to learn\n" .. name .. "!",
        "But, " .. mon .. "\ncan't learn more",
        "can't learn more\nthan 4 moves!",
        "Delete an older\nmove to make room",
        "move to make room\nfor " .. name .. "?",
    }
    -- _TryingToLearnText endings: cont, para, cont, para, cont, done.
    self.askEndings = { "cont", "para", "cont", "para", "cont", "done" }
    self.askPage = 1
    self.askShown = false
    self.askFrames = 0
    self.askHold = 0
    self.menu.columns = 1
    self.menu:show({"YES", "NO"}, self:guard(function(index)
        if index == 1 then
            self:showReplacement()
        else
            self:showStopConfirmation()
        end
    end), self:guard(function() self:showStopConfirmation() end))
    self.menu.isActive = false
end

function LearningState:showStopConfirmation()
    self.viewGeneration = self.viewGeneration + 1
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
    self.phase = "stop"
    -- _AbandonLearningText. YES (item 0) falls through to DidNotLearnText.
    -- NO (item 1) jumps back to DontAbandonLearning.
    self.prompt = "Abandon learning\n" .. moveData[self.pendingMove].name .. "?"
    self.menu:show({"YES", "NO"}, self:guard(function(index)
        if index == 2 then self:showAsk(); return end
        local result = self:resolveChoice("decline")
        self.results[#self.results + 1] = result
        -- data/text/text_4.asm _DidNotLearnText. The name is the first row,
        -- `line` prints "did not learn", and `cont` scrolls that row up
        -- before the move name and "!".
        self:message({self.pokemon.name .. "\ndid not learn",
            "did not learn\n" .. moveData[self.pendingMove].name .. "!"}, "declined")
    end), self:guard(function() self:showAsk() end))
end

function LearningState:showReplacement(selected)
    self.viewGeneration = self.viewGeneration + 1
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
    self.phase = "replace"
    -- _WhichMoveToForgetText, then the hlcoord 4,7 b=4 c=14 list.
    self.prompt = "Which move should\nbe forgotten?"
    local options = {}
    for _, key in ipairs(self.pokemon.moves) do
        local move = moveData[key]
        options[#options + 1] = move.name .. "  " .. (self.pokemon.pp[key] or 0) .. "/" .. move.maxPP
    end
    self.menu.columns = 1
    -- learn_move.asm writes the move when the list returns it. There is no
    -- "Forget X and learn Y?" page. OneTwoAndText, then PoofText on that
    -- same line, then ForgotAndText and LearnedMove1Text.
    self.menu:show(options, self:guard(function(index)
        self.slot = index
        if Teaching.protectedMove(self.pokemon.moves[self.slot]) then
            self:message({"HM techniques can't be deleted!"}, "protected-hm"); return
        end
        local result = self:resolveChoice("learn", self.slot)
        self.results[#self.results + 1] = result
        if result.kind == "failed" then self:message({"That machine could not be used."}, "failed"); return end
        local forgotten = moveData[result.forgotten].name
        local learned = moveData[result.move].name
        local mon = self.pokemon.name
        -- OneTwoAndText is text_pause (DelayFrames 30, no button). The
        -- text_asm then plays SFX_SWAP and PoofText continues the same
        -- line, followed by another text_pause. ForgotAndText then shows
        -- the forgotten move and "And...". Nothing waits for a new A
        -- until that prompt.
        self:message({
            { text = "1, 2 and...", ending = "pause", sound = "SFX_SWAP" },
            { text = "1, 2 and... Poof!", ending = "pause" },
            { text = mon .. " forgot\n" .. forgotten .. "!", ending = "para" },
            { text = "And...", ending = "prompt" },
            { text = mon .. " learned\n" .. learned .. "!", ending = "prompt" },
        }, "learned")
    end), self:guard(function() self:showAsk() end))
    if selected then self.menu.selectedIndex = selected end
end

function LearningState:finish(kind)
    if not self.active or not self:isTop() then return end
    local callback = self.onComplete
    local result = {kind = kind, results = self.results, pending = #self.pokemon:getPendingMoveChoices()}
    self.onComplete = nil
    self.machine:pop()
    if callback then callback(result) end
end

function LearningState:update()
    self.dialog:update()
    if self.requestedClose and self:isTop() then self:finish(self.requestedClose) end
end

function LearningState:turnAskPage()
    -- Same hold as the battle-message patch. The frame that reveals a page
    -- does not accept A, and the page stays up for 10 frames. A hold that
    -- began earlier has to last 12 frames after that before it turns the page.
    if not self.askShown then
        self.askShown = true
        self.askFrames = 0
        self.askHold = 0
        return
    end
    self.askFrames = self.askFrames + 1
    if self.askFrames < 10 then return end
    local held = playdate.buttonIsPressed(playdate.kButtonA)
    self.askHold = held and self.askHold + 1 or 0
    if not playdate.buttonJustPressed(playdate.kButtonA) and self.askHold < 12 then return end
    self.askPage = self.askPage + 1
    self.askShown = false
    self.askFrames = 0
    self.askHold = 0
    -- Leave viewGeneration alone. Bumping it invalidates the YES/NO
    -- callback showAsk just installed, so NO on the last page does nothing.
    gfx.sprite.addDirtyRect(0, 0, 400, 240)
    if self.askPage >= #self.askPages then self.menu.isActive = true end
end

function LearningState:handleInput()
    if not self.active then return end
    if self.waitForRelease then
        if not playdate.buttonIsPressed(playdate.kButtonA) and not playdate.buttonIsPressed(playdate.kButtonB) then
            self.waitForRelease = false
        end
        return
    end
    if self.phase == "message" then self.dialog:handleInput()
    elseif self.phase == "ask" and self.askPages and self.askPage < #self.askPages then self:turnAskPage()
    else self.menu:handleInput() end
    if self.requestedAdvance and self.active then self:nextChoice() end
    if self.requestedClose and self.active then self:finish(self.requestedClose) end
end

function LearningState:getSnapshot()
    local line = self.dialog.lines[self.dialog.currentLine]
    return {mode=self.teaching and "machine" or "level", item=self.teaching and self.teaching:getSnapshot().item or "none", input_blocked = self.waitForRelease == true, phase = self.phase, move = self.pendingMove or "", choice_id = self.choiceId or 0,
        selected = self.menu.selectedIndex, message_kind = self.messageKind or "",
        dialog_ready = self.dialog.isActive and line ~= nil and self.dialog.charIndex >= #line,
        remaining = self.pokemon and #self.pokemon:getPendingMoveChoices() or 0,
        pokemon = self.pokemon and self.pokemon.species or ""}
end

function LearningState:battleUnderneath()
    local machine = self.machine
    if not machine or type(machine.stack) ~= "table" then return nil end
    for _, state in ipairs(machine.stack) do
        if state == self then return nil end
        if state.name == "battle" and state.scene then return state end
    end
    return nil
end

-- data/text_boxes.asm MESSAGE_BOX is hlcoord 0, 12 through 19, 17.
-- Text is hlcoord 1, 14 and 1, 16. PromptText puts ▼ at 18, 16.
function LearningState:drawLearnBox(text, ending)
    GbFont.drawBox(TitleIdle.textBox(0, 12, 18, 4))
    local row1, row2 = text or "", nil
    local newline = row1:find("\n", 1, true)
    if newline then
        row2 = row1:sub(newline + 1)
        local extra = row2:find("\n", 1, true)
        if extra then row2 = row2:sub(1, extra - 1) end
        row1 = row1:sub(1, newline - 1)
    end
    if row1 ~= "" then GbFont.drawString(row1, 1, 14) end
    if row2 and row2 ~= "" then GbFont.drawString(row2, 1, 16) end
    self.boxBlink = (self.boxBlink or 0) + 1
    if Dialog.showsArrow(ending) and math.floor(self.boxBlink / 15) % 2 == 0 then
        GbFont.drawChar("▼", 18, 16)
    end
end

-- yes_no_menu_strings.asm YES_NO is two_option_menu 4, 3 at hlcoord 14, 7.
-- Cursor lb bc, 8, 15. NEXT is two rows, so NO is row 10.
function LearningState:drawYesNo()
    if not self.menu.isActive or self.menu.options[1] ~= "YES" then return end
    local menu = NamingScreen.yesNoBox()
    GbFont.drawBox(menu.box)
    GbFont.drawFitString("YES", menu.textCol, menu.yesRow)
    GbFont.drawFitString("NO", menu.textCol, menu.noRow)
    local cursorRow = self.menu.selectedIndex == 1 and menu.yesRow or menu.noRow
    GbFont.drawFitChar(TitleIdle.CURSOR, menu.cursorCol, cursorRow)
end

-- learn_move.asm TryingToLearn: hlcoord 4, 7 / b=4 / c=14. FormatMovesString
-- copies the name and <NEXT> only. Text starts at hlcoord 6, 8.
-- wTopMenuItemY=8, wTopMenuItemX=5. BIT_DOUBLE_SPACED_MENU is set, so the
-- cursor steps one row.
function LearningState:drawMoveList()
    GbFont.drawBox(TitleIdle.textBox(4, 7, 14, 4))
    for index, key in ipairs(self.pokemon.moves) do
        local row = 7 + index
        if index == self.menu.selectedIndex then
            GbFont.drawFitChar(TitleIdle.CURSOR, 5, row)
        end
        GbFont.drawString(moveData[key].name, 6, row)
    end
end

function LearningState:draw()
    if not self.active then return end
    local x, y = gfx.getDrawOffset()
    gfx.setDrawOffset(0, 0)
    -- LearnMove calls SaveScreenTilesToBuffer1 and prints over that copy.
    -- The overworld or the battle under this state already drew this frame,
    -- so the field stays behind the box. Do not clear it white.
    local battle = self:battleUnderneath()
    if battle then battle:draw() end
    if self.phase == "message" then
        self.dialog:draw()
    elseif self.phase == "replace" then
        self:drawMoveList()
        self:drawLearnBox(self.prompt, "done")
    elseif self.phase ~= "idle" and self.phase ~= "closed" then
        local spoken = self.prompt
        local ending = "done"
        if self.phase == "ask" and self.askPages then
            spoken = self.askPages[self.askPage]
            ending = (self.askEndings and self.askEndings[self.askPage]) or "done"
        end
        self:drawLearnBox(spoken, ending)
        self:drawYesNo()
    end
    gfx.setDrawOffset(x, y)
end
