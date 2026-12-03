-- Delegation only: root composes these methods into its NPCTradeState subclass.
-- Never registers a state, imports a parent controller or owns progression.
RocketHideoutStoryController = {}
local gfx <const> = playdate.graphics
local turns <const> = {down = "left", left = "up", up = "right", right = "down"}
-- gfx/overworld/spinners.png tiles 0-3, one per facility VRAM id.
-- data/tilesets/spinner_tiles.asm FacilitySpinnerArrows.
local FACILITY_ARROW_ROWS <const> = {
    ["20"] = {"1222....", "1.222...", "1..222..", "1...222.", "1....222", "1.....22", "1......2", "11111111"},
    ["21"] = {"11111111", "1......2", "1.....22", "1....222", "1...222.", "1..222..", "1.222...", "1222...."},
    ["30"] = {"....2221", "...222.1", "..222..1", ".222...1", "222....1", "22.....1", "2......1", "11111111"},
    ["31"] = {"11111111", "2......1", "22.....1", "222....1", ".222...1", "..222..1", "...222.1", "....2221"},
}
local FACILITY_SPINNER_CELLS <const> = {
    ["pokered:FACILITY:cell:20-30-20-30"] = true,
    ["pokered:FACILITY:cell:21-31-21-31"] = true,
    ["pokered:FACILITY:cell:21-21-20-20"] = true,
    ["pokered:FACILITY:cell:31-31-30-30"] = true,
}
function RocketHideoutStoryController.enter(state)
    state.hideoutScene = nil
end
function RocketHideoutStoryController.advance(state)
    if not state.plan or state.plan.scene ~= "rocket-hideout" then
        return false
    end
    if not state:valid() or not state:isTop() then
        return true
    end
    local script <const> = state.plan.scene_script
    if not state.hideoutScene then
        state.hideoutScene = {index = 1, ticks = 0}
        if script == "guard-exit" then
            local receipt = state.plan.confirmed_receipt
            local labels = {}
            if receipt then
                assert(receipt.id == state.id and receipt.won and state.session:trainerDefeated(state.id),
                    "confirmed Game Corner guard receipt required")
                labels = {"_GameCornerRocketBattleEndText", "_MoneyForWinningText"}
            end
            labels[#labels + 1] = "_GameCornerRocketAfterBattleText"
            state:source(labels, function()
                state:advance()
            end)
            return true
        elseif script == "spinner" then
            local origin <const> = state.plan.origin
            if state.player.gridX ~= origin.x + RocketHideoutStory.padding(state.zone.stableID)
                or state.player.gridY ~= origin.y then
                state:fail("outside-source-spinner")
                return true
            end
        elseif script == "poster" then
            state:source({"_GameCornerPosterSwitchBehindPosterText"}, function()
                local ok, reason = RocketHideoutStory.integration().openEntrance(state.game)
                if not ok then
                    state:fail(reason)
                    return
                end
                state:finish()
            end)
            return true
        elseif script == "elevator" then
            -- Inventory ownership is checked again at selection, after dialogue.
            state:source({"_WhichFloorText"}, function()
                state.phase, state.waiting = "hideout-floor", "floor"
                local entries <const> = RocketHideoutStory.scenes().elevator
                local labels = {}
                for _, entry in ipairs(entries) do
                    labels[#labels + 1] = entry.floor
                end
                local choose = state:guard(function(index)
                    state.menu:hide()
                    if index == nil then
                        state:finish()
                        return
                    end
                    local ok, reason = RocketHideoutStory.selectFloor(state.session, entries[index].floor)
                    if ok then
                        state.game.lastElevator = {place = "hideout", floor = entries[index].floor}
                        state:finish()
                    else
                        state:fail(reason)
                    end
                end)
                state.menu:show(labels, choose, function()
                    choose(nil)
                end)
            end)
            return true
        else
            state:fail("unsupported-Hideout-scene")
            return true
        end
    end
    if script == "guard-exit" then
        local x = state.player.gridX - RocketHideoutStory.padding(state.zone.stableID)
        local paths = RocketHideoutStory.scenes().guard.paths
        local path = (state.player.gridY == 6 or x == 8) and paths.direct or paths.around
        local index = state.hideoutScene.index
        local direction = path[index]
        if direction then
            state.hideoutScene.index = index + 1
            state:startNPCMove({id = state.id, direction = direction})
        else
            local ok, reason = state.session:transact({flags = {[RocketHideoutStory.GUARD_LEFT] = false},
                trainers = {[state.id] = true}, items = {}},
                {flags = {[RocketHideoutStory.GUARD_LEFT] = true}, items = {}})
            if not ok then
                state:fail(reason)
                return true
            end
            state.hideoutScene.departed = true
            state:cancelNPCMove()
            RocketHideoutStory.integration().reconcileActors(state.game)
            state:finish()
        end
    elseif script == "spinner" then
        local index <const> = state.hideoutScene.index
        local direction <const> = state.plan.path[index]
        if direction then
            state.hideoutScene.index = index + 1
            state:startMove(direction)
        else
            state:finish()
        end
    end
    return true
end
local function facilityArrowGrid(key)
    if not FACILITY_SPINNER_CELLS[key] then return nil end
    local hex = key:match("cell:(%x+%-%x+%-%x+%-%x+)$")
    local ids = {}
    for part in hex:gmatch("%x+") do ids[#ids + 1] = part end
    local tl = FACILITY_ARROW_ROWS[ids[1]]
    local tr = FACILITY_ARROW_ROWS[ids[2]]
    local bl = FACILITY_ARROW_ROWS[ids[3]]
    local br = FACILITY_ARROW_ROWS[ids[4]]
    local grid = {}
    for y = 1, 8 do
        grid[y] = tl[y] .. tr[y]
        grid[y + 8] = bl[y] .. br[y]
    end
    return grid
end
function RocketHideoutStoryController.clearFacilityArrows(state)
    for _, sprite in ipairs(state.facilityArrows or {}) do
        sprite:remove()
    end
    state.facilityArrows = nil
end
function RocketHideoutStoryController.swapFacilitySpinnerTiles(state, arrows)
    RocketHideoutStoryController.clearFacilityArrows(state)
    if not arrows or not state.zone or not state.zone.tiles or not SpriteFactory then return end
    state.facilityArrows = {}
    local size <const> = TILE_SIZE or 32
    for y, row in ipairs(state.zone.tiles) do
        for x, key in ipairs(row) do
            local grid = type(key) == "string" and facilityArrowGrid(key) or nil
            if grid then
                local image <const> = SpriteFactory.makeSprite(grid, {0, 0})
                local sprite <const> = gfx.sprite.new(image)
                sprite:setCenter(0, 0)
                sprite:moveTo((x - 1) * size, (y - 1) * size)
                sprite:setZIndex(40)
                sprite:add()
                state.facilityArrows[#state.facilityArrows + 1] = sprite
            end
        end
    end
end
function RocketHideoutStoryController.update(state)
    if not state.hideoutScene or not state.plan or state.plan.scene_script ~= "spinner"
        or not state:valid() or not state:isTop() or state.phase ~= "move" then
        if state.facilityArrows then RocketHideoutStoryController.clearFacilityArrows(state) end
        return
    end
    -- Native 8-frame cell interpolation stays in Player. Facing advances once
    -- per remaining simulated step, and bit 0 of that count selects the arrow
    -- tiles (engine/overworld/spinners.asm LoadSpinnerArrowTiles).
    local scene <const> = state.hideoutScene
    local path <const> = state.plan.path or {}
    local remaining <const> = #path - scene.index + 2
    if scene.arrowRemaining ~= remaining then
        scene.arrowRemaining = remaining
        scene.facing = turns[scene.facing or state.player.facing]
        RocketHideoutStoryController.swapFacilitySpinnerTiles(state, remaining % 2 == 1)
    end
    state.player:setImage(SpriteFactory.playerStand[scene.facing or state.player.facing])
end
function RocketHideoutStoryController.handleButton(state, button)
    if state.phase ~= "hideout-floor" or not state:valid() or not state:isTop() then
        return false
    end
    if button == "up" then
        state.menu.selectedIndex = (state.menu.selectedIndex - 2) % 3 + 1
    elseif button == "down" then
        state.menu.selectedIndex = state.menu.selectedIndex % 3 + 1
    elseif button == "a" then
        state.menu.onSelect(state.menu.selectedIndex)
    elseif button == "b" then
        state.menu.onCancel()
    end
    return true
end
function RocketHideoutStoryController.draw(state)
    if state.phase ~= "hideout-floor" or not state:valid() then
        return
    end
    gfx.pushContext()
    gfx.setDrawOffset(0, 0)
    gfx.clearClipRect()
    state.menu:draw(244, 96, 140, 84)
    gfx.popContext()
end
function RocketHideoutStoryController.exit(state)
    RocketHideoutStoryController.clearFacilityArrows(state)
    if state.hideoutScene and state.plan.scene_script == "guard-exit" and not state.hideoutScene.departed then
        for _, lease in pairs(state.npcLeases or {}) do
            state.game.npcManager.motion:releaseScript(lease, true)
        end
        state.npcLeases, state.npcMove = {}, nil
    end
    state.hideoutScene = nil
end
