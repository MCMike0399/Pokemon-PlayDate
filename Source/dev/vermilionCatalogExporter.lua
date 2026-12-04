-- Private milestone 5.4 catalog. Immutable package reads and native renderers
-- only; never materialize a provider, install actors or evaluate visibility.
VermilionCatalogExporter = {}
local gfx <const> = playdate.graphics
local shared <const> = CeruleanCatalogExporter
local root <const> = "data/vermilionPreparation/"
local kinds <const> = {"terrain", "viewport", "collision", "actors", "events"}
local shipFrames <const> = {0, 4, 124, 130, 137, 138, 258, 770, 1153, 1154, 1156, 1276, 1280, 1283}
local grassSourceFrames <const> = {0, 7, 8, 15, 16, 23, 24, 31}
local prepared
local registered
local pinnedActors

local function keys(source)
    local result = {}
    for key in pairs(source) do result[#result + 1] = key end
    table.sort(result)
    return result
end

function VermilionCatalogExporter.maps()
    local result = {}
    for _, name in ipairs(SourceMaps.names()) do
        if SourceMaps.entry(name).path == root .. name .. ".json" then
            result[#result + 1] = name
        end
    end
    return result
end

function VermilionCatalogExporter.actors()
    if pinnedActors then return pinnedActors end
    local result = {}
    local previous = SourceMaps.record("data/sourceSlice/sprites.json").sprites
    for source, strip in pairs(SourceMaps.record(root .. "sprites.json").sprites) do
        result[source] = {owner = previous[source] and "cerulean" or "vermilion", strip = strip}
    end
    pinnedActors = result
    return result
end

function VermilionCatalogExporter.tiles()
    local previous = PewterCatalogExporter.legacyTiles()
    for key in pairs(shared.tiles()) do previous[key] = true end
    local result = {}
    local function consider(key)
        if not previous[key] then
            assert(SourceMaps.hasTile(key), "vermilion palette tile missing")
            result[key] = true
        end
    end
    -- The explicit compare already holds the first inventory. Decoding
    -- compact.json again beside it is the reload that dies. A resident
    -- catalogue is read in place; otherwise each map entry supplies its palette.
    if SourceMaps.catalogueIsResident and SourceMaps.catalogueIsResident() then
        local metadata = SourceMaps._sharedCompact()
        for _, name in ipairs(VermilionCatalogExporter.maps()) do
            for _, key in ipairs(metadata.maps[name].palette) do
                if not previous[key] then
                    assert(metadata.tiles[key])
                    result[key] = true
                end
            end
        end
        return result
    end
    for _, name in ipairs(VermilionCatalogExporter.maps()) do
        for _, key in ipairs(SourceMaps.descriptor(name).palette) do
            consider(key)
        end
    end
    if SourceMaps.releaseUnsharedTileIndex then SourceMaps.releaseUnsharedTileIndex() end
    return result
end

function VermilionCatalogExporter.poses()
    local result = {}
    for source, entry in pairs(VermilionCatalogExporter.actors()) do
        for _, pose in ipairs(shared.poseInventory({[source] = entry.strip}, entry.owner)) do
            pose.owner = entry.owner
            result[#result + 1] = pose
        end
    end
    table.sort(result, function(a, b) return a.name < b.name end)
    return result
end

function VermilionCatalogExporter.hiddenEvents(name, descriptor)
    return shared.hiddenEvents(name, root .. "scripts.json", descriptor)
end

-- Counts derive from the pinned package's definitions. Shared families are
-- explicit dependencies, not duplicate PNGs or overlapping ownership claims.
function VermilionCatalogExporter.inventory()
    -- Registration only checks the row shape. Building the declaration list
    -- beside the packages already installed for this boot does not fit.
    if VisualCatalog.registering and VisualCatalog.registering() then
        return {images = {{path = "vermilion-registration.png", width = 32, height = 32,
            category = "registration", mask = false}}}
    end
    local result = {images = {}, shared_images = {}, map_count = 0, tile_count = 0,
        actor_strip_count = 0, source_frame_count = 0, directional_pose_count = 0,
        new_actor_strip_count = 0, new_source_frame_count = 0, new_pose_count = 0}
    local seen = {}
    local function add(target, name, width, height, category, mask)
        local path <const> = name .. ".png"
        assert(not seen[path], "duplicate Vermilion declaration")
        seen[path] = true
        target[#target + 1] = {path = path, width = width, height = height,
            category = category, mask = mask or false}
    end
    local function asset(target, name, width, height, category, composites)
        add(target, name, width, height, category)
        add(target, name .. "__mask", width, height, category, true)
        if composites then
            for _, background in ipairs({"white", "black", "texture"}) do
                add(target, name .. "__" .. background, width, height, category .. "-background")
            end
        end
    end
    -- The explicit compare already holds the first inventory and its catalogue.
    -- Widths, heights, and palette keys do not need that decode beside them.
    local provider = WorldDeltas.definitionProvider and WorldDeltas.definitionProvider()
    if provider and provider.releaseCatalogue then provider:releaseCatalogue() end
    if SourceMaps._releaseSharedCompact then SourceMaps._releaseSharedCompact() end
    if VisualCatalog._dropProtectedCache then VisualCatalog._dropProtectedCache() end
    collectgarbage("collect")
    local mapNames = VermilionCatalogExporter.maps()
    local sizes = {}
    for _, name in ipairs(mapNames) do
        local width, height = SourceMaps.mapSize(name)
        sizes[name] = { width, height }
        if GameBootstrap then GameBootstrap.yieldIfDue() end
    end
    local tileList = keys(VermilionCatalogExporter.tiles())
    local packageMaps <const> = SourceMaps.record(root .. "manifest-entries.json").maps
    -- Map sizes and tile keys are copied out. Drop the previous catalogue
    -- before the declaration rows, and again before the next compact decode.
    provider = WorldDeltas.definitionProvider and WorldDeltas.definitionProvider()
    if provider and provider.releaseCatalogue then provider:releaseCatalogue() end
    if SourceMaps._releaseSharedCompact then SourceMaps._releaseSharedCompact() end
    if VisualCatalog._dropProtectedCache then VisualCatalog._dropProtectedCache() end
    collectgarbage("collect")
    local released = playdate.file.open("catalog-mark.txt", playdate.file.kFileAppend)
    if released then released:write("vermilion-catalogue-released\t" .. tostring(collectgarbage("count")) .. "\n"); released:close() end
    for _, name in ipairs(mapNames) do
        result.map_count = result.map_count + 1
        local width, height = sizes[name][1], sizes[name][2]
        if GameBootstrap then GameBootstrap.yieldIfDue() end
        for _, kind in ipairs(kinds) do
            local viewport <const> = kind == "viewport"
            add(result.images, "vermilion-" .. name .. "-" .. kind,
                viewport and 400 or width * 32, viewport and 240 or height * 32,
                viewport and "map-viewport" or kind == "events" and "events-warps-connections" or kind)
        end
    end
    assert(result.map_count == #keys(packageMaps), "Vermilion package map membership differs")
    for name, entry in pairs(packageMaps) do
        assert(SourceMaps.entry(name).path == entry.path and entry.path == root .. name .. ".json",
            "Vermilion map belongs to another package")
    end
    for _, key in ipairs(tileList) do
        result.tile_count = result.tile_count + 1
        asset(result.images, "tile_imported_" .. VisualCatalog.stableName(key), 32, 32, "imported-tile", false)
    end
    local actors = VermilionCatalogExporter.actors()
    for _, source in ipairs(keys(actors)) do
        local entry <const> = actors[source]
        local strip <const> = entry.strip
        local owned <const> = entry.owner == "vermilion"
        local target <const> = owned and result.images or result.shared_images
        result.actor_strip_count = result.actor_strip_count + 1
        if owned then result.new_actor_strip_count = result.new_actor_strip_count + 1 end
        asset(target, entry.owner .. "-strip-" .. source, strip.size[1] * 2, strip.size[2] * 2, "source-strip", true)
        for _, index in ipairs(keys(strip.frames)) do
            result.source_frame_count = result.source_frame_count + 1
            if owned then result.new_source_frame_count = result.new_source_frame_count + 1 end
            asset(target, entry.owner .. "-frame-" .. source .. "-" .. index, 32, 32, "source-frame", true)
        end
    end
    for _, pose in ipairs(VermilionCatalogExporter.poses()) do
        local owned <const> = pose.owner == "vermilion"
        result.directional_pose_count = result.directional_pose_count + 1
        if owned then result.new_pose_count = result.new_pose_count + 1 end
        asset(owned and result.images or result.shared_images, pose.name, 32, 32, pose.owner .. "-character", true)
    end
    local ship = SourceMaps.record("data/vermilionShip/art.json")
    asset(result.images, "vermilion-ship-hull", #ship.hull.cells[1] * 32, #ship.hull.cells * 32, "ship-source-art", true)
    asset(result.images, "vermilion-ship-smoke", 32, 32, "ship-source-art", true)
    asset(result.images, "vermilion-ship-water", 32, 32, "ship-source-art", true)
    for _, frame in ipairs(shipFrames) do
        add(result.images, "vermilion-ship-frame-" .. frame, ship.map_width_cells * 32,
            ship.band.height_cells * 32, "ship-presentation")
    end
    local field = SourceMaps.record("data/fieldMoves.json")
    for _, palette in ipairs({"228", "128"}) do
        asset(result.images, "vermilion-cut-palette-" .. palette, 32, 32, "cut-source-art", true)
    end
    for frame = 0, field.tree_frames - 1 do
        add(result.images, "vermilion-cut-frame-" .. frame, 64, 32, "cut-presentation")
    end
    result.grass_leaf_palette_count = 2
    result.grass_source_sample_count = #grassSourceFrames
    result.grass_native_update_count = field.grass_frames // 2
    for _, palette in ipairs({228, 128}) do
        asset(result.images, "vermilion-grass-leaf-palette-" .. palette, 16, 16, "grass-source-art", true)
    end
    for _, frame in ipairs(grassSourceFrames) do
        add(result.images, "vermilion-grass-source-frame-" .. frame, 128, 96, "grass-source-presentation")
    end
    for update = 0, result.grass_native_update_count - 1 do
        add(result.images, "vermilion-grass-native-update-" .. update, 128, 96, "grass-native-presentation")
    end
    table.sort(result.images, function(a, b) return a.path < b.path end)
    table.sort(result.shared_images, function(a, b) return a.path < b.path end)
    pinnedActors = nil
    -- fieldMoves.json is about 542KB decoded and is still in scope here.
    -- compact.json does not fit beside it on the second inventory.
    ship, field, actors = nil, nil, nil
    -- Row build can touch the catalogue again. Drop that decode, and the
    -- previous protection list, before compact.json is parsed again.
    if provider and provider.releaseCatalogue then provider:releaseCatalogue() end
    if SourceMaps._releaseSharedCompact then SourceMaps._releaseSharedCompact() end
    if VisualCatalog._dropProtectedCache then VisualCatalog._dropProtectedCache() end
    collectgarbage("collect")
    local before = playdate.file.open("catalog-mark.txt", playdate.file.kFileAppend)
    if before then before:write("vermilion-before-reload\t" .. tostring(collectgarbage("count")) .. "\n"); before:close() end
    -- A second declaration list is already live here during the contract's
    -- explicit compare. compact.json parsed beside that list is the reload
    -- that dies. Leave the catalogue released; the next _sharedCompact loads
    -- it after that list is gone. The single-inventory reload still fits.
    if provider and provider.retargetCatalogue and SourceMaps._sharedCompact
        and collectgarbage("count") < 12000 then
        provider:retargetCatalogue(SourceMaps._sharedCompact())
    end
    local after = playdate.file.open("catalog-mark.txt", playdate.file.kFileAppend)
    if after then after:write("vermilion-after-reload\t" .. tostring(collectgarbage("count")) .. "\n"); after:close() end
    return result
end

function VermilionCatalogExporter.writer(sink)
    if not prepared then
        VermilionCatalogExporter.warm()
    end
    assert(prepared, "Vermilion art must be warmed before catalog writing")
    local actors = VermilionCatalogExporter.actors()
    local poses = VermilionCatalogExporter.poses()
    -- inventory() walks every map beside the declaration list and does not
    -- fit a second time. Shared rows are the unowned strips and poses.
    local sharedImages = {}
    local function addShared(name, width, height, category, mask)
        sharedImages[#sharedImages + 1] = {path = name .. ".png", width = width, height = height,
            category = category, mask = mask or false}
    end
    local function assetShared(name, width, height, category)
        addShared(name, width, height, category)
        addShared(name .. "__mask", width, height, category, true)
        for _, background in ipairs({"white", "black", "texture"}) do
            addShared(name .. "__" .. background, width, height, category .. "-background")
        end
    end
    for _, source in ipairs(keys(actors)) do
        local entry = actors[source]
        if entry.owner ~= "vermilion" then
            local strip = entry.strip
            assetShared(entry.owner .. "-strip-" .. source, strip.size[1] * 2, strip.size[2] * 2, "source-strip")
            for _, index in ipairs(keys(strip.frames)) do
                assetShared(entry.owner .. "-frame-" .. source .. "-" .. index, 32, 32, "source-frame")
            end
        end
    end
    for _, pose in ipairs(poses) do
        if pose.owner ~= "vermilion" then
            assetShared(pose.name, 32, 32, pose.owner .. "-character")
        end
    end
    table.sort(sharedImages, function(a, b) return a.path < b.path end)
    local report = {schema = 1, source_revision = "af519899719f0754965776faac0e836a3b906e6d",
        maps = {}, tiles = {}, strips = {}, characters = poses,
        shared_images = sharedImages, ship = {}, cut = {},
        grass = {source_hz = 60, native_hz = 30, source_position_count = 32,
            native_update_count = 16, source_samples = {}, native_samples = {},
            leaf_source = "gfx/battle/move_anim_1.png", leaf_tile = 6,
            palette_values = {228, 128}, frame_numbering = "zero-based; positions are frame + 1",
            sampling = "second source position per two-VBlank native interval",
            crop = "128x96; aligned 2x2 replacement at 32,16; facing target at 32,16"},
        review_status = "unreviewed; root native size/motion/purity inspection required",
        phase_policy = "explicit-zero; shared BLUE world poses retain protected legacy-omitted"}
    for _, key in ipairs(keys(VermilionCatalogExporter.tiles())) do
        local tile <const> = SourceMaps.tile(key)
        local stem <const> = "tile_imported_" .. VisualCatalog.stableName(key)
        sink.asset(stem, TileRegistry.renderImportedGrid(tile.grid, TileFactory.renderGrid), "imported-tile", false)
        report.tiles[#report.tiles + 1] = {stable_key = key, path = stem .. ".png"}
    end
    for _, name in ipairs(VermilionCatalogExporter.maps()) do
        report.maps[#report.maps + 1] = shared.mapImages(name, sink, "vermilion", VermilionCatalogExporter.hiddenEvents)
    end
    for _, source in ipairs(keys(actors)) do
        local entry <const> = actors[source]
        local strip <const> = entry.strip
        if entry.owner == "vermilion" then
            sink.asset("vermilion-strip-" .. source, shared.sourceStrip(source), "source-strip", true)
            for _, index in ipairs(keys(strip.frames)) do
                sink.asset("vermilion-frame-" .. source .. "-" .. index, shared.frame(source, tonumber(index)), "source-frame", true)
            end
        end
        report.strips[#report.strips + 1] = {source = source, owner = entry.owner, source_path = strip.source,
            source_sha256 = strip.sha256, size = strip.size, frames = keys(strip.frames),
            standing = strip.standing, walking = strip.walking, fixed = strip.fixed, mapping = strip.mapping}
    end
    for _, pose in ipairs(report.characters) do
        if pose.owner == "vermilion" then
            sink.asset(pose.name, CeruleanContent.poseImage(pose.source, pose.pose, pose.direction), "vermilion-character", true)
        end
    end
    for _, name in ipairs({"hull", "smoke", "water"}) do
        sink.asset("vermilion-ship-" .. name, prepared.ship[name], "ship-source-art", true)
    end
    local ship <const> = VermilionShipArt.data()
    for _, frame in ipairs(shipFrames) do
        local state <const> = VermilionShipTimeline.at(frame)
        local image <const> = shared.render(ship.map_width_cells * 32, ship.band.height_cells * 32,
            gfx.kColorWhite, function() end)
        VermilionShipArt.render(image, state)
        sink.save("vermilion-ship-frame-" .. frame, image, "ship-presentation")
        report.ship[#report.ship + 1] = state
    end
    for index, palette in ipairs({228, 128}) do
        sink.asset("vermilion-cut-palette-" .. palette, prepared.cut.treeFrames[index], "cut-source-art", true)
    end
    for frame, image in ipairs(prepared.cutFrames) do
        sink.save("vermilion-cut-frame-" .. (frame - 1), image, "cut-presentation")
        report.cut[#report.cut + 1] = {frame = frame - 1, palette = frame % 2 == 1 and 128 or 228,
            split_shift = frame * 2, crop = "64x32; target at 16,0; production ground and clipped split tree"}
    end
    for _, palette in ipairs({228, 128}) do
        sink.asset("vermilion-grass-leaf-palette-" .. palette, prepared.grass.palettes[palette], "grass-source-art", true)
    end
    for _, frame in ipairs(grassSourceFrames) do
        sink.save("vermilion-grass-source-frame-" .. frame, prepared.grassSourceFrames[frame], "grass-source-presentation")
        report.grass.source_samples[#report.grass.source_samples + 1] = {source_frame = frame, source_position = frame + 1}
    end
    for index, image in ipairs(prepared.grassNativeFrames) do
        local update <const> = index - 1
        local frame <const> = FieldMoveState.grassSourceFrame(update)
        sink.save("vermilion-grass-native-update-" .. update, image, "grass-native-presentation")
        report.grass.native_samples[#report.grass.native_samples + 1] = {
            native_update = update, source_frame = frame, source_position = frame + 1
        }
    end
    return report
end

function VermilionCatalogExporter.warm()
    if prepared then
        return prepared
    end
    -- Rendered frames stay out of bootstrap. Registration only records
    -- ownership; the writer warms this private draw record on demand.
    local field <const> = FieldMoves.data()
    local cut = {active = true, phase = "effect", frame = 0, effect = FieldMoves.effectData(),
        preview = {key = "cut", target = {x = 0.5, y = 0},
            cells = {{x = 0.5, y = 0, after = "pokered:OVERWORLD:cell:2c-2c-2c-2c"}}}}
    cut.treeFrames, cut.ground = FieldMoveState.prepareTreePresentation(cut.effect, cut.preview)
    local frames = {}
    for frame = 0, field.tree_frames - 1 do
        cut.frame = frame
        frames[#frames + 1] = shared.render(64, 32, gfx.kColorWhite, function() FieldMoveState.draw(cut) end)
    end
    local grass <const> = FieldMoveState.prepareGrassPresentation(FieldMoves.effectData(), {
        target = {x = 1, y = 0.5},
        cells = {
            {x = 1, y = 0.5, after = "pokered:OVERWORLD:cell:2c-2c-2c-2c"},
            {x = 2, y = 0.5, after = "pokered:OVERWORLD:cell:2c-2c-2c-2c"},
            {x = 1, y = 1.5, after = "pokered:OVERWORLD:cell:2c-2c-2c-2c"},
            {x = 2, y = 1.5, after = "pokered:OVERWORLD:cell:2c-2c-2c-2c"}
        }
    })
    local sourceFrames, nativeFrames = {}, {}
    local function renderGrass(sourceFrame)
        return shared.render(128, 96, gfx.kColorWhite, function()
            FieldMoveState.drawGrassPresentation(grass, sourceFrame, 0, 0)
        end)
    end
    for _, frame in ipairs(grassSourceFrames) do
        sourceFrames[frame] = renderGrass(frame)
    end
    for update = 0, field.grass_frames // 2 - 1 do
        nativeFrames[#nativeFrames + 1] = renderGrass(FieldMoveState.grassSourceFrame(update))
    end
    prepared = {ship = VermilionShipArt.images(), cut = cut, cutFrames = frames,
        grass = grass, grassSourceFrames = sourceFrames, grassNativeFrames = nativeFrames}
    VermilionShipTimeline.data()
    return prepared
end

function VermilionCatalogExporter.register()
    assert(not registered, "Vermilion catalog already prepared")
    if BootTrace then BootTrace.mark("VermilionCatalogExporter.register.begin") end
    local tiles <const> = VermilionCatalogExporter.tiles()
    local maps, npcs = {}, {}
    for _, name in ipairs(VermilionCatalogExporter.maps()) do maps[SourceMaps.entry(name).id] = true end
    for source, entry in pairs(VermilionCatalogExporter.actors()) do
        if entry.owner == "vermilion" then npcs[CeruleanContent.key(source)] = true end
    end
    registered = true
    local exporter = VisualCatalog.registerExporter("vermilion", {
        inventory = VermilionCatalogExporter.inventory, writer = VermilionCatalogExporter.writer,
        ownsZone = function(zone) return maps[zone.stableID] == true end,
        ownsTile = function(key) return tiles[key] ~= nil end,
        ownsNPC = function(key) return npcs[key] == true end,
    })
    if BootTrace then BootTrace.mark("VermilionCatalogExporter.register.end") end
    return exporter
end
