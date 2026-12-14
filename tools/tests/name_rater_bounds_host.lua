local root = arg[1]
assert(root and root ~= "", "usage: lua name_rater_bounds_host.lua <repo>")

dofile(root .. "/Source/game/namingState.lua")
dofile(root .. "/Source/game/story.lua")

SourceEventHandlers = {}
assert(NameRater.hooked() == true, "name rater hook is off")

local queries = {}
currentZone = {
    width = 6,
    height = 4,
    sourceEventsAt = function(self, x, y)
        if math.type(x) ~= "integer" or math.type(y) ~= "integer"
            or x < 0 or y < 0 or x >= self.width or y >= self.height then
            error("zone coordinate outside bounds")
        end
        queries[#queries + 1] = string.format("%d,%d", x, y)
        if x == 2 and y == 1 then
            return { { id = NameRater.OBJECT, kind = "objects" } }
        end
        if x == 1 and y == 1 then
            return { { id = "pokered:NAME_RATERS_HOUSE:signs:1", kind = "background_events" } }
        end
        return {}
    end,
}

local presented = 0
local seen = nil
NameRater.present = function(game)
    presented = presented + 1
    seen = game
    return true
end

local game = { token = "red" }

local skipped = Story.tryNameRater(game, 5, 4)
assert(skipped == false, "off-map press was consumed")
assert(#queries == 0, "off-map press queried events")
assert(presented == 0, "off-map press dispatched")

local dispatched = Story.tryNameRater(game, 2, 1)
assert(dispatched == true, "in-map name rater was not consumed")
assert(presented == 1, "in-map name rater was not dispatched")
assert(seen == game, "dispatch saw a different game")
assert(queries[1] == "2,1", "in-map name rater was not queried")

local other = Story.tryNameRater(game, 1, 1)
assert(other == false, "a different in-map event was consumed")
assert(presented == 1, "a different in-map event was dispatched")
assert(queries[2] == "1,1", "the other in-map tile was not queried")

local empty = Story.tryNameRater(game, 0, 0)
assert(empty == false, "an empty in-map tile was consumed")
assert(presented == 1, "an empty in-map tile was dispatched")
assert(queries[3] == "0,0", "the empty tile was not queried")

print("name-rater-bounds ok")
