-- Immutable Blue content for the next source-map batch. Geometry, encounters,
-- bindings, actors and event execution remain in their shared owners.
CeruleanContent = {}
local contentName <const> = "cerulean"
local packages = {}
local installed = false
local signsInstalled = false
local actorMetadata
local rendered = {}
local walks = {}
local baseRoot <const> = "data/sourceSlice/"

local function yieldIfDue()
    if GameBootstrap then
        GameBootstrap.yieldIfDue()
    end
end

local function copy(value, cooperative)
    if type(value) ~= "table" then
        return value
    end
    local result = {}
    for key, item in pairs(value) do
        result[key] = copy(item, cooperative)
        if cooperative then
            yieldIfDue()
        end
    end
    return result
end
local function recordIndex(root, recordName, field)
    return SourceEvents._contentField(root, recordName, field)
end
local function immutableDigest(recordName, field, id)
    local found = recordIndex(baseRoot, recordName, field)[id]
    for _, root in pairs(packages) do
        local candidate = recordIndex(root, recordName, field)[id]
        assert(not found or not candidate or found == candidate, "conflicting immutable source package record")
        found = found or candidate
    end
    return found
end
local function immutableLookup(recordName, field, id)
    return SourceEvents._contentRecord(immutableDigest(recordName, field, id))
end
local function catalog(recordName, field)
    local result = {}
    for id, digest in pairs(recordIndex(baseRoot, recordName, field)) do
        result[id] = copy(SourceEvents._contentRecord(digest))
    end
    return result
end

-- Hold only the fields needed for this conflict pass. The loader's weak
-- references may otherwise disappear during registration and be decoded again
-- for each ID. These strong references end before transforms/registration.
local function checkImmutableRecords(index, recordName, field)
    yieldIfDue()
    local previousFields = {recordIndex(baseRoot, recordName, field)}
    yieldIfDue()
    for _, root in pairs(packages) do
        previousFields[#previousFields + 1] = recordIndex(root, recordName, field)
        yieldIfDue()
    end
    for id, digest in pairs(index.records[recordName][field]) do
        for _, previous in ipairs(previousFields) do
            assert(not previous[id] or previous[id] == digest, "conflicting immutable source package record")
            yieldIfDue()
        end
    end
end

-- Generated indexes validate duplicate text/art by canonical record checksum.
-- Only explicit registration activates a package; catalog presence does not.
function CeruleanContent.registerPackage(name, root, transform, transformIdentity)
    assert(type(name) == "string" and name ~= contentName and not packages[name], "unique source package required")
    assert(type(root) == "string" and root:match("^data/[%w_/]+/$"), "source package data root required")
    if (not transform or transformIdentity)
        and SourceEvents._registerRegionDeclaration(name, root, transformIdentity) then
        SourceEvents.registerTextSource(name, CeruleanContent.text)
        packages[name] = root
        yieldIfDue()
        return
    end
    yieldIfDue()
    local index = SourceEvents._contentIndex(root)
    yieldIfDue()
    if not (ShippedDataPolicy and ShippedDataPolicy.immutableContent()) then
        checkImmutableRecords(index, "dialogue", "texts")
        checkImmutableRecords(index, "sprites", "sprites")
    end
    local overrides, trainers
    if transform then
        -- The story adapter reads and edits a sparse set. Preserve untouched
        -- descriptors and rosters as lazy digests, including ordinary trainers.
        local function records(field, fallback)
            return setmetatable({}, {__index = function(values, id)
                yieldIfDue()
                local digest = field[id] or (fallback and fallback[id])
                local value = copy(SourceEvents._contentRecord(digest), true)
                rawset(values, id, value)
                yieldIfDue()
                return value
            end})
        end
        -- Signs had precedence in the merged digest table. Resolve directly
        -- from those same fields instead of allocating/copying that table.
        local events = records(index.records.events.signs, index.records.events.events)
        -- The adapter retains existing bespoke trainer rosters as well as
        -- trainers changed into bespoke story encounters by its additions.
        for id in pairs(index.bespoke_trainers) do
            local _ = events[id]
            yieldIfDue()
        end
        local extra
        yieldIfDue()
        overrides, extra = transform(events, {
            trainers = records(index.records.trainers.trainers),
            rival_classes = records(index.records.trainers.rival_classes),
        })
        yieldIfDue()
        assert(type(overrides) == "table" and type(extra) == "table", "detached content transform required")
        setmetatable(overrides, nil)
        trainers = copy(index.ordinary_trainers, true)
        for id, descriptor in pairs(overrides) do
            trainers[id] = descriptor.kind == "trainer" and index.records.trainers.trainers[id] or nil
            if descriptor.kind == "trainer" then
                assert(trainers[id], "source package roster missing")
            end
            yieldIfDue()
        end
        for id, definition in pairs(extra) do
            assert(not trainers[id], "duplicate story trainer")
            trainers[id] = copy(definition, true)
            yieldIfDue()
        end
    end
    yieldIfDue()
    SourceEvents._registerContent(name, index, {"events", "signs"}, trainers or index.ordinary_trainers, nil, overrides)
    SourceEvents.registerTextSource(name, CeruleanContent.text)
    packages[name] = root
    yieldIfDue()
end

function CeruleanContent.text(label)
    return copy(assert(immutableLookup("dialogue", "texts", label), "missing Blue source text: " .. tostring(label)))
end

function CeruleanContent.trainers()
    return catalog("trainers", "trainers")
end

function CeruleanContent.rivalClasses()
    return catalog("trainers", "rival_classes")
end

function CeruleanContent.events()
    return catalog("events", "events")
end

function CeruleanContent.signs()
    return catalog("events", "signs")
end

-- zEndgame keeps its own event owner. zRemainder is a content package,
-- registered from KantoScenes.install. Both catalogs still install strips
-- that are not already in the content-cache sprite digest. A second copy of
-- a cached strip is ignored; two catalogs must agree.
local EXTRA_SPRITE_CATALOGS <const> = {
    "data/zEndgame/sprites.json",
    "data/zRemainder/sprites.json",
}
local extraSprites
function CeruleanContent.releaseDepartedStrips()
    -- zEndgame and zRemainder strips are a second sprite catalogue. Rendered
    -- frames are rebuilt by the next map's installArt after definition.begin.
    -- prepareArt publishes unmapped actors through this same cache. Pallet's
    -- Oak is endgame_sprite_oak, and any other non-cerulean_ family uses the
    -- cache the same way. Drop every factory slot that still points at a
    -- cached frame, including cerulean_ and endgame_ keys, before the cache
    -- is cleared. A prefix filter leaves the table in SpriteFactory.npc, and
    -- the next installArt asserts "source actor art replaced".
    extraSprites = nil
    if SpriteFactory and type(SpriteFactory.npc) == "table" then
        for key, images in pairs(SpriteFactory.npc) do
            if type(key) == "string" and (key:sub(1, 9) == "cerulean_"
                or key:sub(1, 8) == "endgame_"
                or (rendered[key] ~= nil and rendered[key] == images)) then
                SpriteFactory.npc[key] = nil
            end
        end
    end
    rendered = {}
    walks = {}
end
local function sameValue(left, right)
    if type(left) ~= type(right) then
        return false
    end
    if type(left) ~= "table" then
        return left == right
    end
    for key, value in pairs(left) do
        if not sameValue(value, right[key]) then
            return false
        end
    end
    for key in pairs(right) do
        if left[key] == nil then
            return false
        end
    end
    return true
end

local function loadExtraSprites()
    if extraSprites then
        return extraSprites
    end
    local found = {}
    for _, path in ipairs(EXTRA_SPRITE_CATALOGS) do
        local data = assert(json.decodeFile(path), "imported sprite catalog missing")
        assert(data.schema == 1 and data.source_revision == "af519899719f0754965776faac0e836a3b906e6d",
            "unverified imported sprite catalog")
        for name, strip in pairs(data.sprites) do
            if not immutableDigest("sprites", "sprites", name) then
                local previous = found[name]
                assert(not previous or sameValue(previous, strip), "conflicting imported sprite strip")
                found[name] = previous or strip
            end
            yieldIfDue()
        end
    end
    extraSprites = found
    return found
end

local function spriteRecord(source)
    local digest = immutableDigest("sprites", "sprites", source)
    if digest then
        return assert(SourceEvents._contentRecord(digest), "missing Blue source sprite: " .. tostring(source))
    end
    return assert(loadExtraSprites()[source], "missing Blue source sprite: " .. tostring(source))
end

function CeruleanContent.sprite(source)
    return copy(spriteRecord(source))
end

-- Internal validation projection: resolve every read through the same content
-- owner, and detach only the pose fields consumed by SourceActors.
function CeruleanContent._spritePoseMetadata(source)
    local strip = spriteRecord(source)
    return {standing = copy(strip.standing), fixed = copy(strip.fixed)}
end

function CeruleanContent.key(source)
    local known = immutableDigest("sprites", "sprites", source) or loadExtraSprites()[source]
    assert(known, "unknown Blue source actor")
    return "cerulean_" .. source:lower()
end

-- Pure world-pose policy shared with the catalog. Raw source frames remain
-- four-shade provenance, not a replacement for the protected BLUE family.
function CeruleanContent.poseImage(source, pose, facing)
    assert(pose == "stand" or pose == "walk" or pose == "alternate", "unknown source pose")
    assert(facing == "down" or facing == "up" or facing == "left" or facing == "right",
        "unknown source facing")
    if source == "SPRITE_BLUE" and pose == "stand" then
        return assert(SpriteFactory.npc.rival[facing], "protected BLUE pose missing")
    end
    if source == "SPRITE_MOM" and pose == "stand" then
        return assert(SpriteFactory.npc.mom[facing], "protected MOM pose missing")
    end
    if source == "SPRITE_DAISY" and pose == "stand" then
        return assert(SpriteFactory.npc.daisy[facing], "protected DAISY pose missing")
    end
    if source == "SPRITE_DAISY" then
        -- Mom has no walking frames. Daisy keeps the imported walk after "w"
        -- becomes the protected white. Omit patternPhase: SDK 3.1.2 does not
        -- treat an explicit {0,0} as the omitted phase BLUE already uses.
        local strip = spriteRecord(source)
        local direction = strip.fixed and "down" or facing == "right" and "left" or facing
        local index = assert(strip.walking[direction], "Daisy has no walking frame")
        local grid = assert(strip.frames[tostring(index)], "missing Daisy walking frame")
        local transformed = {}
        for row, cells in ipairs(grid) do
            transformed[row] = cells:gsub("w", ".")
        end
        local image = SpriteFactory.makeSprite(transformed)
        if not strip.fixed and (facing == "right"
            or pose == "alternate" and (facing == "down" or facing == "up")) then
            image = SpriteFactory.flipped(image)
        end
        return image
    end
    local strip = spriteRecord(source)
    local direction = strip.fixed and "down" or facing == "right" and "left" or facing
    local index = (pose == "stand" and strip.standing or strip.walking)[direction]
    local grid = assert(strip.frames[tostring(index)], "missing original actor frame")
    local image
    if source == "SPRITE_BLUE" then
        -- Existing BLUE uses greyhair and the legacy omitted-phase renderer.
        -- SDK 3.1.2 renders omitted phase differently from explicit zero. Keep
        -- its additive strides in that family; never normalize protected art.
        local greyhair = {}
        for row, cells in ipairs(grid) do
            -- Protected BLUE walking still collapses OBJ color 1 to the
            -- greyhair white. Faithful imports now store that shade as
            -- opaque "w"; "1" remains for any older grid.
            greyhair[row] = cells:gsub("w", "."):gsub("1", ".")
        end
        image = SpriteFactory.makeSprite(greyhair)
    else
        image = SpriteFactory.makeSprite(grid, {0,0})
    end
    if not strip.fixed and (facing == "right"
        or pose == "alternate" and (facing == "down" or facing == "up")) then
        image = SpriteFactory.flipped(image)
    end
    return image
end

function CeruleanContent.poseAtTick(tick)
    assert(type(tick) == "number" and tick % 1 == 0 and tick >= 1 and tick <= 8,
        "bounded source animation tick required")
    local phase = (tick // 2) % 4
    return phase == 1 and "walk" or phase == 3 and "alternate" or "stand"
end

function CeruleanContent.installArt(definition)
    assert(definition.source_revision == "af519899719f0754965776faac0e836a3b906e6d", "unverified actor definition")
    local selected = {}
    for _, event in ipairs(definition.events.objects) do
        local key = CeruleanContent.key(event.sprite)
        assert(SpriteFactory.npc[key] == nil or SpriteFactory.npc[key] == rendered[key], "source actor art replaced")
        selected[event.sprite] = key
    end
    for source, key in pairs(selected) do
        if not rendered[key] then
            local strip = CeruleanContent.sprite(source)
            local images = {}
            for direction in pairs(strip.standing) do
                images[direction] = CeruleanContent.poseImage(source, "stand", direction)
            end
            if images.left then
                images.right = CeruleanContent.poseImage(source, "stand", "right")
            end
            rendered[key] = images
        end
        SpriteFactory.npc[key] = rendered[key]
    end
end

function CeruleanContent.stepImage(source, facing, tick)
    local pose = CeruleanContent.poseAtTick(tick)
    local key = CeruleanContent.key(source)
    local standing = SpriteFactory.npc[key]
    if not standing then
        CeruleanContent.installArt({
            source_revision = "af519899719f0754965776faac0e836a3b906e6d",
            events = {objects = {{sprite = source}}},
        })
        standing = assert(SpriteFactory.npc[key], "source actor art not installed")
    end
    if pose == "stand" then
        return assert(standing[facing], "source actor has no standing pose")
    end
    if not walks[source] then
        local strip = spriteRecord(source)
        local images, alternate = {}, {}
        for direction in pairs(strip.walking) do
            images[direction] = CeruleanContent.poseImage(source, "walk", direction)
            alternate[direction] = (direction == "down" or direction == "up")
                and SpriteFactory.flipped(images[direction]) or images[direction]
        end
        if images.left then
            images.right = SpriteFactory.flipped(images.left)
            alternate.right = images.right
        end
        walks[source] = { images = images, alternate = alternate }
    end
    local frames = walks[source]
    return assert((pose == "walk" and frames.images or frames.alternate)[facing], "source actor has no walking pose")
end

local function metadata(definition, event, runtimeGame)
    local result = {visibility={}}
    if definition.name == "Museum1F" and event.source_index == 5 then
        result.visibility[1] = {group="quest", id="EVENT_GOT_OLD_AMBER", equals=false}
    end
    if actorMetadata then
        local scene = actorMetadata(definition, event, runtimeGame)
        for _, condition in ipairs(scene.visibility or {}) do
            result.visibility[#result.visibility + 1] = copy(condition)
        end
    end
    return result
end

function CeruleanContent.install(metadataResolver)
    assert(metadataResolver == nil or type(metadataResolver) == "function", "actor metadata callback required")
    if installed then
        assert(metadataResolver == nil or metadataResolver == actorMetadata, "actor metadata resolver replaced")
        return
    end
    actorMetadata = metadataResolver
    SourceEvents.registerTextSource(contentName, CeruleanContent.text)
    local index = SourceEvents._contentIndex(baseRoot)
    SourceEvents._registerContent(contentName, index, {"events"}, index.records.trainers.trainers)
    SourceActors.registerContent("source", {
        sprite = CeruleanContent.sprite,
        spritePoseMetadata = CeruleanContent._spritePoseMetadata,
        key = CeruleanContent.key,
        stepImage = CeruleanContent.stepImage,
        install = CeruleanContent.installArt,
        metadata = metadata,
    })
    installed = true
end

-- Keep the established separate sign registration and content identity.
function CeruleanContent.installSigns()
    if signsInstalled then
        return
    end
    local index = SourceEvents._contentIndex(baseRoot)
    SourceEvents._registerContent("cerulean-signs", index, {"signs"}, nil, "cerulean-signs")
    SourceEvents.registerTextSource("cerulean-signs", CeruleanContent.text)
    signsInstalled = true
end

-- SourceEvents owns SDK registration scopes, including this adapter's lazy
-- package membership and install guards. Nested/error scopes restore by reference.
function CeruleanContent._registrationScope()
    local oldPackages, oldInstalled, oldSigns, oldMetadata = packages, installed, signsInstalled, actorMetadata
    local scoped = {}
    for name, root in pairs(packages) do
        scoped[name] = root
    end
    packages = scoped
    return function()
        packages, installed, signsInstalled, actorMetadata = oldPackages, oldInstalled, oldSigns, oldMetadata
    end
end
