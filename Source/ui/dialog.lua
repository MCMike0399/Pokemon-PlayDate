-- Lane E: run `python3 tools/visual/compare.py <reviewed-baseline> <candidate> --protected-preservation`
-- (docs/validation/visual-catalog.md) and update baselines only for dialog-box pixels.
-- Do not regenerate other catalog art. The overworld, battle messages, and Oak's speech share this font.
import "game/gameOptions"
import "game/gbFont"

local gfx <const> = playdate.graphics

Class("Dialog")

function Dialog:init()
    self.lines = {}
    self.currentLine = 1
    self.charIndex = 0
    self.isActive = false
    self.onComplete = nil
    self.blinkTimer = 0
    self.revealTimer = 0
    self.holdFrames = 0
    self.pageShown = false
    self.shownFrames = 0
end

-- home/text.asm PrintText. MESSAGE_BOX is two rows of 18 tiles. An explicit
-- newline is the second row. A third row, or a form feed, starts the next
-- page. A row longer than 18 tiles breaks at the last space, or at 18 when
-- the word itself is longer.
function Dialog.wrapLine(text, width)
    width = width or 18
    -- pokered 's is one column (charmap $bd). Counting the apostrophe and
    -- the letter separately wraps a possessive a column early and, with the
    -- two-tile draw, leaves the gap in "CHARIZARD' s".
    local chars = {}
    local index = 1
    while index <= #text do
        local nextIndex
        if TitleIdle and TitleIdle.nextTile then
            nextIndex = TitleIdle.nextTile(text, index)
        else
            nextIndex = utf8.offset(text, 2, index) or (#text + 1)
        end
        chars[#chars + 1] = text:sub(index, nextIndex - 1)
        index = nextIndex
    end
    if #chars <= width then return {text} end
    local chunks, i = {}, 1
    while i <= #chars do
        local last = math.min(i + width - 1, #chars)
        if last == #chars then
            chunks[#chunks + 1] = table.concat(chars, "", i, last)
            break
        end
        local breakAt
        for j = last, i, -1 do
            if chars[j] == " " then breakAt = j break end
        end
        if breakAt and breakAt > i then
            chunks[#chunks + 1] = table.concat(chars, "", i, breakAt - 1)
            i = breakAt + 1
            while chars[i] == " " do i = i + 1 end
        else
            chunks[#chunks + 1] = table.concat(chars, "", i, last)
            i = last + 1
        end
    end
    if #chunks == 0 then chunks[1] = "" end
    return chunks
end

local function splitOn(text, sep)
    local parts, start = {}, 1
    while true do
        local found = text:find(sep, start, true)
        if not found then
            parts[#parts + 1] = text:sub(start)
            return parts
        end
        parts[#parts + 1] = text:sub(start, found - 1)
        start = found + #sep
    end
end

-- PromptText, Paragraph and _ContText place ▼ at hlcoord 18, 16 and wait.
-- DoneText does not. A page with no recorded ending does not either.
function Dialog.showsArrow(ending)
    return ending == "prompt" or ending == "para" or ending == "cont"
end

-- home/text.asm TextCommand_PAUSE. Joypad skips the wait when A or B is
-- already held. Otherwise DelayFrames 30. DelayFrames is one 60Hz vblank,
-- and a Playdate frame is two of those, so the wait is 15 ticks. The next
-- command then runs with no new press. learn_move.asm uses this for
-- OneTwoAndText and PoofText.
Dialog.TEXT_PAUSE_FRAMES = 30 * 30 // 60

function Dialog.paginate(text)
    local pages = {}
    local function emit(rows)
        if #rows == 0 then return end
        pages[#pages + 1] = table.concat(rows, "\n")
    end
    local paragraphs = splitOn(text, "\f")
    if text:sub(-1) == "\f" then paragraphs[#paragraphs] = nil end
    for _, paragraph in ipairs(paragraphs) do
        local rows = {}
        local function push(row)
            if #rows == 2 then emit(rows) rows = {} end
            rows[#rows + 1] = row
        end
        for _, hard in ipairs(splitOn(paragraph, "\n")) do
            for _, chunk in ipairs(Dialog.wrapLine(hard, 18)) do push(chunk) end
        end
        emit(rows)
    end
    if #pages == 0 then pages[1] = "" end
    return pages
end

function Dialog:show(lines, onComplete)
    assert(type(lines) == "table" and #lines > 0, "nonempty dialogue required")
    self.font = gfx.getFont()
    self.lines, self.legacy, self.arrows, self.fanfares = {}, {}, {}, {}
    self.pauses, self.sounds = {}, {}
    self.pauseFrames = 0
    self.receiptHold = nil
    self.receiptStarted = nil
    for _, entry in ipairs(lines) do
        local text, ending, fanfare, sound = entry, nil, nil, nil
        if type(entry) == "table" then
            text, ending, fanfare, sound = entry.text, entry.ending, entry.fanfare, entry.sound
        end
        assert(type(text) == "string" and utf8.len(text), "valid UTF-8 dialogue required")
        local pages = Dialog.paginate(text)
        for index, page in ipairs(pages) do
            self.lines[#self.lines + 1] = page
            self.legacy[#self.lines] = false
            -- A wrapped overflow is not its own prompt. The command's ending
            -- belongs to the last row pair.
            self.arrows[#self.arrows + 1] = index == #pages and Dialog.showsArrow(ending) or false
            -- The sound command follows the whole text_far, so it belongs
            -- to the last page of that label.
            self.fanfares[#self.fanfares + 1] = index == #pages and fanfare or false
            -- text_pause belongs to that same last page. A wrapped overflow
            -- is not its own pause.
            self.pauses[#self.pauses + 1] = index == #pages and ending == "pause" or false
            self.sounds[#self.sounds + 1] = index == #pages and sound or false
        end
    end
    self.currentLine = 1
    self.charIndex = 0
    self.isActive = true
    self.onComplete = onComplete
    self.blinkTimer = 0
    self.revealTimer = 0
    self.holdFrames = 0
    self.pageShown = false
    self.shownFrames = 0
end

function Dialog:update()
    if not self.isActive then return end

    local line = self.lines[self.currentLine]
    if self.charIndex < #line then
        self.revealTimer = self.revealTimer + 1
        local speed = GameOptions.textSpeed()
        local interval = speed == "SLOW" and 3 or speed == "MEDIUM" and 2 or 1
        local held = playdate.buttonIsPressed(playdate.kButtonA)
        if held or self.revealTimer % interval == 0 then
            local count = held and 8 or speed == "FAST" and 3 or 1
            for _ = 1, count do
                if self.charIndex >= #line then
                    break
                end
                self.charIndex = SourceText.nextBoundary(line, self.charIndex)
            end
        end
    else
        self.blinkTimer = self.blinkTimer + 1
    end
end

function Dialog:handleInput()
    if not self.isActive then return end

    local line = self.lines[self.currentLine]
    -- A held or mashed while the typewriter is still running used to count
    -- toward the confirm. The frame that finished the line then dismissed it
    -- before draw, so the box showed a prefix ("VENUSAUR is dam", "RED used
    -- REVIVE") and the next say replaced it. Finish the line first. The
    -- complete line has to be the one on screen for 10 frames, the same
    -- minimum the battle script already uses, before a later new A can turn
    -- the page. A hold that is already down does not. Golden-path auto-input
    -- presses A every frame; that press still cannot skip the wait.
    if self.charIndex < #line then
        self.holdFrames = 0
        self.pageShown = false
        self.shownFrames = 0
        if playdate.buttonJustPressed(playdate.kButtonA) then
            self.charIndex = #line
        end
        return
    end
    -- home/text.asm TextCommand_SOUND plays when the text_far finishes,
    -- then WaitForSoundToFinish, then the next command. No button starts
    -- it. home/text_script.asm still waits for a button after the whole
    -- script. Pages without a fanfare keep the 10-frame edge below.
    local fanfare = self.fanfares and self.fanfares[self.currentLine]
    if fanfare and not self.receiptStarted and KantoAudio and KantoAudio.beginReceipt then
        KantoAudio.beginReceipt(fanfare)
        self.receiptStarted = true
        self.receiptHold = true
    end
    if self.receiptHold then
        if KantoAudio and KantoAudio.textHold and KantoAudio.textHold() > 0 then
            return
        end
        self.receiptHold = nil
        self.holdFrames = 0
        self.pageShown = false
        self.shownFrames = 0
        if self.currentLine < #self.lines then
            self:advance()
            return
        end
    end
    -- TextCommand_PAUSE does not place ▼ and does not wait for a new A.
    -- A or B already held skips DelayFrames. Otherwise the page stays for
    -- TEXT_PAUSE_FRAMES and the next command runs on its own.
    if self.pauses and self.pauses[self.currentLine] then
        local held = playdate.buttonIsPressed(playdate.kButtonA)
            or playdate.buttonIsPressed(playdate.kButtonB)
        self.pauseFrames = (self.pauseFrames or 0) + 1
        if held or self.pauseFrames >= Dialog.TEXT_PAUSE_FRAMES then
            local sound = self.sounds and self.sounds[self.currentLine]
            self.pauseFrames = 0
            if sound and KantoAudio and KantoAudio.playSFX then
                KantoAudio.playSFX(sound)
            end
            self:advance()
        end
        return
    end
    if not self.pageShown then
        self.pageShown = true
        self.holdFrames = 0
        self.shownFrames = 0
        return
    end
    self.shownFrames = self.shownFrames + 1
    if self.shownFrames < 10 then
        return
    end
    -- pokered home/print_text.asm PrintLetterDelay only shortens the
    -- per-letter wait while A is held. home/joypad2.asm
    -- WaitForTextScrollButtonPress then requires hJoyPressed, a new edge.
    -- A button that is still down after the last letter must not turn the
    -- page: that is how the next queued say (EXP, a stat change, recoil)
    -- replaced the line before it had been read.
    if playdate.buttonJustPressed(playdate.kButtonA) then
        self.holdFrames = 0
        self.pageShown = false
        self.shownFrames = 0
        self:advance()
    end
end

-- The same reveal/advance seam serves native keys and SDK contracts.
function Dialog:advance()
    if not self.isActive then return end
    local line = self.lines[self.currentLine]
    if self.charIndex < #line then
        self.charIndex = #line
        -- Direct advance() is how a contract presents a finished page and
        -- then acknowledges it on the next handleInput. The typewriter path
        -- above does not come through here, so a mash cannot use this.
        self.pageShown = true
        self.shownFrames = 10
    else
        self.currentLine = self.currentLine + 1
        self.charIndex = 0
        self.blinkTimer = 0
        self.pageShown = false
        self.shownFrames = 0
        self.receiptStarted = nil
        self.receiptHold = nil
        self.pauseFrames = 0
        if self.currentLine > #self.lines then
            self.isActive = false
            local callback = self.onComplete
            self.onComplete = nil
            if callback then callback() end
        end
    end
end

function Dialog:draw(settled)
    local line = self.lines[self.currentLine]
    -- advance() steps past the last page and clears isActive. A settled
    -- caller still wants that finished page, in this font, until the next line.
    if not line and settled and not self.isActive and #self.lines > 0 then
        line = self.lines[#self.lines]
    end
    if not self.isActive and not (settled and line) then return end
    if not line then return end
    local ox, oy = gfx.getDrawOffset()
    gfx.setDrawOffset(0, 0)
    -- The 20 by 13 map ends at y 234. Cover the rest so a battle message bar
    -- drawn underneath does not show a black strip below the border.
    gfx.setColor(gfx.kColorWhite)
    gfx.fillRect(0, 234, 400, 6)
    -- data/text_boxes.asm MESSAGE_BOX is hlcoord 0, 12 through 19, 17.
    -- Text is placed at bccoord 1, 14. The second row is hlcoord 1, 16.
    -- constants/charmap.asm puts ▼ at $ee.
    -- home/text.asm:214 PromptText does ldcoord_a 18, 16.
    -- home/joypad2.asm:71 HandleDownArrowBlinkTiming blinks that same tile.
    GbFont.drawBox(TitleIdle.textBox(0, 12, 18, 4))
    -- settled means the page is complete. The shift question uses that so
    -- YES/NO shares the screen with the whole line, not the typewriter prefix.
    local shown = (self.isActive and not settled) and string.sub(line, 1, self.charIndex) or line
    local row1, row2 = shown, nil
    local newline = shown:find("\n", 1, true)
    if newline then
        row1 = shown:sub(1, newline - 1)
        row2 = shown:sub(newline + 1)
    end
    local function clip(text)
        local out, count, index = {}, 0, 1
        while index <= #text and count < 18 do
            local nextIndex
            if TitleIdle and TitleIdle.nextTile then
                nextIndex = TitleIdle.nextTile(text, index)
            else
                nextIndex = utf8.offset(text, 2, index) or (#text + 1)
            end
            out[#out + 1] = text:sub(index, nextIndex - 1)
            count = count + 1
            index = nextIndex
        end
        return table.concat(out)
    end
    if row1 ~= "" then GbFont.drawString(clip(row1), 1, 14) end
    if row2 and row2 ~= "" then GbFont.drawString(clip(row2), 1, 16) end
    if self.isActive and self.arrows[self.currentLine] and self.charIndex >= #line
        and math.floor(self.blinkTimer / 15) % 2 == 0 then
        GbFont.drawChar("▼", 18, 16)
    end
    gfx.setDrawOffset(ox, oy)
end
