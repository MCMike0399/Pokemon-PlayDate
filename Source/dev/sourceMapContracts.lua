-- Root-run SDK contracts. No host Lua execution or replacement SDK globals.
SourceMapContracts = {}

local function equal(actual, expected)
    assert(actual == expected, "expected " .. tostring(expected) .. ", got " .. tostring(actual))
end

local function same(a, b)
    equal(type(a), type(b))
    if type(a) ~= "table" then
        equal(a, b)
        return
    end
    for key, value in pairs(a) do same(value, b[key]) end
    for key in pairs(b) do assert(a[key] ~= nil, "unexpected field") end
end

local function rejects(fn)
    assert(not pcall(fn), "expected rejection")
end

local function scope(fn, factory)
    local oldRegistry, oldList, oldZone = zoneRegistry, zoneList, currentZone
    local oldStory = Story.currentContext()
    local oldOwner, oldRng = GameSession.activeRNGSession(), RulesRNG.toData()
    local ids = WorldTiles:maxID()
    local sprites = playdate.graphics.sprite.spriteCount()
    local context = GameContext({ sessionLocationPolicy = PewterWorld.locationPolicy() })
    assert(context.session:setIntro({ stage = "done", starter = "squirtle", rivalStarter = "bulbasaur" }))
    local registry = TileRegistry()
    local provider = (factory or PewterWorld.createProvider)(context, registry)
    zoneRegistry, zoneList, currentZone = {}, {}, nil
    local ok, problem = pcall(function()
        WorldDeltas._withDefinitionProvider(provider, function() fn(provider, registry, context) end)
    end)
    context.npcManager:clear()
    provider:disposeCache()
    SourceMaps.releaseRetainedRuntime()
    zoneRegistry, zoneList, currentZone = oldRegistry, oldList, oldZone
    if GameSession.activeRNGSession() == context.session then context.session:deactivateRNG() end
    if oldOwner then oldOwner:activateRNG() else RulesRNG.restoreData(oldRng) end
    Story.bind(oldStory)
    equal(WorldTiles:maxID(), ids)
    equal(playdate.graphics.sprite.spriteCount(), sprites)
    if not ok then error(problem, 0) end
end

-- Pinned extension records only; no replacement SDK globals or campaign maps.
local function extensionScope(fn)
    local records = assert(json.decodeFile("dev/sourceMapFixture.json"))
    SourceMaps._withRecords(records, function()
        scope(fn, function(context, registry)
            local profiles = SourceMaps.legacyProfiles({
                dispatch = function() error("fixture cannot dispatch") end,
                questFlag = function() return false end,
                sourceFlag = function() return false end,
            })
            profiles.source.prepare = nil
            local options = profiles.source.options
            profiles.source.options = function()
                local result = options()
                result.objectDefinition = function(_, event)
                    return { gridX = event.x, gridY = event.y, source_event_id = event.id,
                        sprite = "oak", name = event.text_id }
                end
                return result
            end
            return SourceMaps.createProvider(profiles, registry)
        end)
    end)
end

function SourceMapContracts.run()
    local report = { ok = true, passed = 0, failed = 0, tests = {} }
    local function test(name, fn)
        local ok, problem = pcall(fn)
        report.tests[#report.tests + 1] = { name = name, ok = ok, error = not ok and tostring(problem) or nil }
        if ok then
            report.passed = report.passed + 1
        else
            report.failed = report.failed + 1
            report.ok = false
        end
    end

    test("production Kanto and Pewter traversal preserve Viridian Route2 round trip", function()
        scope(function(provider, _, context)
            local city = provider:ensure("kanto_viridian_city")
            local north = assert(KantoWorld.connection(context, city, 18, 0, "up"))
            equal(north.to, "kanto_route2")
            equal(north.toX, 8)
            equal(north.toY, 71)
            equal(north.facing, "up")
            local route = provider:ensure(north.to)
            local south, handled = PewterWorld.connection(context, route, north.toX, north.toY, "down")
            assert(handled and south, "accepted Route2 return was blocked")
            equal(south.to, "kanto_viridian_city")
            equal(south.toX, 18)
            equal(south.toY, 0)
            equal(south.facing, "down")
            same(assert(KantoWorld.connection(context, route, 8, 71, "down")), south)
        end)
    end)

    test("ordinary decoded Blue encounters resolve all Route22 slots without mutating source", function()
        extensionScope(function(provider)
            local before = SourceMaps.definition("Route22")
            local route = provider:ensure("fixture_Route22")
            local species = { "rattata", "nidoranF", "rattata", "nidoranF", "rattata",
                "nidoranF", "spearow", "spearow", "nidoranM", "nidoranM" }
            local levels = { 3, 3, 4, 4, 2, 2, 3, 5, 3, 4 }
            local weights = { 51, 51, 39, 25, 25, 25, 13, 13, 11, 3 }
            equal(#route.encounters, 10)
            for index, slot in ipairs(route.encounters) do
                equal(slot.species, species[index])
                equal(slot.minLevel, levels[index])
                equal(slot.maxLevel, levels[index])
                equal(slot.weight, weights[index])
            end
            same(SourceMaps.definition("Route22"), before)
            local definition = SourceMaps.padded("Route22")
            local specs = SourceBindings.specs("Route22", definition, function() return false end)
            local options = { dispatch = function() error("fixture cannot dispatch") end,
                questFlag = function() return false end,
                objectDefinition = function(_, event)
                    return { gridX = event.x, gridY = event.y, source_event_id = event.id }
                end }
            local plan = SourceBindings.prepare(definition, specs, options)
            equal(plan.encounterRateByte, 25)
            equal(plan.scope, "source-map-only")
            equal(plan.specs[definition.script.source].status, "blocked")
            local function rejectsSpecies(message)
                local ok, problem = pcall(SourceBindings.prepare, definition, specs, options)
                assert(not ok and tostring(problem):find(message, 1, true), "expected species validation failure")
            end
            definition.encounters.grass.slots[1].species_source = "UNIMPLEMENTED_SPECIES"
            rejectsSpecies("unresolved Blue encounter species")
            definition.encounters.grass.slots[1].species_source = "RATTATA"
            definition.encounters.grass.slots[1].species = "spearow"
            rejectsSpecies("source encounter species mismatch")
        end)
    end)

    test("first Viridian to Route22 connection validates a never-loaded destination", function()
        extensionScope(function(provider, registry, context)
            local city = provider:ensure("kanto_viridian_city")
            local before, ids = provider:snapshot(), registry:maxID()
            equal(zoneRegistry.fixture_Route22, nil)
            local door = assert(KantoWorld.connection(context, city, 0, 16, "left"))
            equal(door.to, "fixture_Route22")
            equal(door.toX, 39)
            equal(door.toY, 8)
            equal(door.facing, "left")
            equal(door.connection, true)
            equal(door.source, SourceMaps.connection("ViridianCity", 0, 16, "left").source)
            same(provider:snapshot(), before)
            equal(registry:maxID(), ids)
            equal(zoneRegistry.fixture_Route22, nil)
            context.sessionLocationPolicy.sliceZones["pokered:ROUTE_22"] = nil
            local blocked, reason = KantoWorld.connection(context, city, 0, 16, "left")
            equal(blocked, nil)
            equal(reason, "blocked-connection-arrival")
            same(provider:snapshot(), before)
        end)
    end)

    test("Viridian to Route22 connection survives eviction and reverses through Kanto", function()
        extensionScope(function(provider, _, context)
            local city = provider:ensure("kanto_viridian_city")
            local route = provider:ensure("fixture_Route22")
            local reverse = assert(KantoWorld.connection(context, route, 39, 8, "right"))
            equal(reverse.to, "kanto_viridian_city")
            equal(reverse.toX, 0)
            equal(reverse.toY, 16)
            provider:ensure("fixture_ViridianSchoolHouse")
            provider:ensure("kanto_route2")
            equal(provider:owns(route), false)
            equal(zoneRegistry.fixture_Route22, nil)
            local before = provider:snapshot()
            local door = assert(KantoWorld.connection(context, city, 0, 16, "left"))
            equal(door.to, "fixture_Route22")
            equal(door.toX, 39)
            equal(door.toY, 8)
            same(provider:snapshot(), before)
            equal(zoneRegistry.fixture_Route22, nil)
        end)
    end)

    test("ordinary manifest connections retain source collision and intro guards", function()
        extensionScope(function(provider, _, context)
            local city = provider:ensure("kanto_viridian_city")
            local function blocked(x, y, direction, expected)
                local door, reason = KantoWorld.connection(context, city, x, y, direction)
                equal(door, nil)
                equal(reason, expected)
            end
            blocked(-1, 16, "left", "invalid-origin")
            blocked(0, 16, "invalid", "invalid-origin")
            city:setTile(0, 16, "base:3")
            blocked(0, 16, "left", "blocked-origin")
            local door, handled, reason = PewterWorld.connection(context, city, 0, 16, "left")
            equal(door, nil)
            equal(handled, true)
            equal(reason, "blocked-origin")
            city:setTile(0, 16, "base:2")
            assert(context.session:setIntro({ stage = "pre_oak" }))
            blocked(0, 16, "left", "intro-gate")
        end)
    end)

    test("manifest arrival guards preserve Viridian errors and evicted terrain deltas", function()
        extensionScope(function(provider, _, context)
            local city = provider:ensure("kanto_viridian_city")
            local route = provider:ensure("fixture_Route22")
            local key = route.registry:key(route.tiles[9][40])
            local function blocked(expected)
                local door, reason = KantoWorld.connection(context, city, 0, 16, "left")
                equal(door, nil)
                equal(reason, expected)
            end
            route:setTile(39, 8, "base:3")
            blocked("blocked-connection-arrival")
            provider:ensure("fixture_ViridianSchoolHouse")
            provider:ensure("kanto_route2")
            equal(zoneRegistry.fixture_Route22, nil)
            blocked("blocked-connection-arrival")
            route = provider:ensure("fixture_Route22")
            route:setTile(39, 8, key)
            local npc = { gridX = 39, gridY = 8 }
            route.npcDefs[#route.npcDefs + 1] = npc
            blocked("occupied-connection-arrival")
            npc.appearsIf = function() return false end
            assert(KantoWorld.connection(context, city, 0, 16, "left"))
            city = provider:ensure("kanto_viridian_city")
            city:setTile(0, 16, "base:3")
            local door, reason = KantoWorld.connection(context, route, 39, 8, "right")
            equal(door, nil)
            equal(reason, "blocked-source-arrival")
            city:setTile(0, 16, "base:2")
            city.npcDefs[#city.npcDefs + 1] = { gridX = 0, gridY = 16 }
            door, reason = KantoWorld.connection(context, route, 39, 8, "right")
            equal(door, nil)
            equal(reason, "occupied-source-arrival")
        end)
    end)

    test("extra decoded maps load ordinary geometry from manifest/cache without regional inventories", function()
        local records = assert(json.decodeFile("dev/sourceMapFixture.json"))
        local before = #SourceMaps.names()
        local sprites, ids, count = playdate.graphics.sprite.spriteCount(), WorldTiles:maxID(), #zoneList
        local oldRegistry, oldList, oldZone = zoneRegistry, zoneList, currentZone
        local read = SourceMaps.record
        SourceMaps.record = function(path)
            assert(path ~= "data/pewterSlice/descriptors.json" and path ~= "data/pewterSlice/compact.json"
                and path ~= "data/pewterSlice/tile-grids.json" and path ~= "data/pewterSlice/doors.json",
                "ordinary extension read regional metadata")
            return read(path)
        end
        local ok, problem = pcall(function()
            SourceMaps._withRecords(records, function()
                -- Route 22 and the school house replace installed maps. The
                -- extension does not add a 223rd manifest name.
                equal(#SourceMaps.names(), before)
                local profiles = SourceMaps.legacyProfiles({ dispatch = function() error("fixture cannot dispatch") end,
                    questFlag = function() return false end, sourceFlag = function() return false end })
                -- Test content adapter supplies only inert NPC data. Geometry,
                -- connections, warps, encounters and cells use production code.
                profiles.source.prepare = nil
                local base = profiles.source.options
                profiles.source.options = function()
                    local options = base()
                    options.objectDefinition = function(_, event)
                        return {gridX=event.x,gridY=event.y,source_event_id=event.id,sprite="oak",name=event.text_id}
                    end
                    return options
                end
                zoneRegistry, zoneList, currentZone = {}, {}, nil
                local provider = SourceMaps.createProvider(profiles, TileRegistry())
                local loaded, failure = pcall(function()
                    equal(#provider:inventory(), before)
                    local school = provider:ensure("fixture_ViridianSchoolHouse")
                    local route = provider:ensure("fixture_Route22")
                    equal(school.width, 13)
                    equal(school.stableID, "pokered:VIRIDIAN_SCHOOL_HOUSE")
                    equal(route.stableID, "pokered:ROUTE_22")
                    local definition = SourceMaps.padded("ViridianCity")
                    local warp = SourceMaps.warpSpec("ViridianCity", definition.events.warps[3])
                    equal(warp.to, "fixture_ViridianSchoolHouse")
                    equal(warp.toX, school.spawn.x + records.extensions["dev/source-map-extension/ViridianSchoolHouse.json"].events.warps[1].x)
                    local door = assert(school:getEdgeDoorAt(4,7,"down"))
                    assert(school:getEdgeDoorAt(5,7,"down"))
                    equal(door.to, "kanto_viridian_city")
                    equal(door.toX, 21)
                    equal(door.toY, 16)
                    local connection = assert(SourceMaps.connection("Route22",39,8,"right"))
                    equal(connection.to,"kanto_viridian_city")
                    equal(connection.x,0)
                    equal(connection.y,16)
                    WorldDeltas._withDefinitionProvider(provider, function()
                        local context = { sessionLocationPolicy = PewterWorld.locationPolicy(),
                            session = { getIntro = function() return {stage="done"} end } }
                        local door, handled = PewterWorld.connection(context,route,39,8,"right")
                        equal(handled,true)
                        equal(assert(door).to,"kanto_viridian_city")
                        equal(door.toX,0)
                        equal(door.toY,16)
                    end)
                    local inverse = assert(SourceMaps.connection("ViridianCity",0,16,"left"))
                    equal(inverse.to,"fixture_Route22")
                    equal(inverse.x,39)
                    equal(inverse.y,8)
                    local surface = provider:surface(route.stableID,provider:export())
                    for y=0,route.height-1 do
                        for x=0,route.width-1 do
                            equal(route.collision[y+1][x+1],surface.collision[y+1][x+1])
                            equal(route.registry:key(route.tiles[y+1][x+1]),SourceMaps.cell("Route22",x,y).key)
                        end
                    end
                end)
                provider:disposeCache()
                if not loaded then error(failure,0) end
            end)
        end)
        SourceMaps.record = read
        zoneRegistry,zoneList,currentZone = oldRegistry,oldList,oldZone
        equal(#SourceMaps.names(),before)
        equal(playdate.graphics.sprite.spriteCount(),sprites)
        equal(WorldTiles:maxID(),ids)
        equal(#zoneList,count)
        if not ok then error(problem,0) end
    end)

    test("both live installation facades share all definitions and load Viridian maps on demand", function()
        local provider = WorldDeltas.definitionProvider()
        equal(PewterWorld.install(game), provider)
        local count = #zoneList
        local zones = KantoWorld.install(game)
        equal(#zoneList, count)
        equal(#provider:inventory(), #SourceMaps.names())
        equal(provider:snapshot().capacity, 2)
        for _, name in ipairs(SourceMaps.names("viridian")) do
            local entry = SourceMaps.entry(name)
            equal(zones[entry.key], zoneRegistry[entry.key])
            assert(provider:owns(zones[entry.key]), "legacy map lookup bypassed shared provider")
        end
    end)

    test("manifest loading is defensive and preserves source coordinate conventions", function()
        for _, name in ipairs(SourceMaps.names()) do
            local entry = SourceMaps.entry(name)
            local raw, padded = SourceMaps.definition(name), SourceMaps.padded(name)
            equal(padded.id, entry.id)
            equal(padded.dimensions.cells[1], entry.width)
            equal(padded.dimensions.cells[2], entry.height)
            same(padded.connections, raw.connections)
            same(padded.encounters, raw.encounters)
            same(padded.directional_rules, raw.directional_rules)
            same(padded.script, raw.script)
            for kind, events in pairs(raw.events) do
                for i, event in ipairs(events) do
                    local actual = padded.events[kind][i]
                    equal(actual.id, event.id)
                    equal(actual.x, event.x + entry.padding)
                    equal(actual.y, event.y)
                    if entry.padding > 0 or entry.profile == "pewter" then
                        equal(actual.source_x, event.x)
                        equal(actual.source_y, event.y)
                    else
                        equal(actual.source_x, nil)
                        equal(actual.source_y, nil)
                    end
                end
            end
            raw.grids[1].grid[1] = "changed"
            entry.spawn.x = -1
            assert(SourceMaps.definition(name).grids[1].grid[1] ~= "changed")
            assert(SourceMaps.entry(name).spawn.x >= 0)
        end
        rejects(function() SourceMaps.definition("UninstalledMap") end)
    end)

    test("source terrain queries detach metadata and follow restored fixture scopes", function()
        -- The resident catalogue is the one that fits. compact() would copy
        -- every map shell on top of it, and that second copy is the allocation
        -- that fails this query. Read the shared catalogue and detach only the
        -- single tile the fixture mutates.
        local shared = SourceMaps._sharedCompact()
        for key, tile in pairs(shared.tiles) do
            same(SourceMaps.terrain(key), tile.terrain)
        end
        equal(SourceMaps.terrain("unregistered-terrain-query"), nil)
        local descriptor = SourceMaps.descriptor("Route2")
        local palette = tonumber(descriptor.tile_rows[1]:sub(1, 2), 16)
        local key = descriptor.palette[palette]
        local original = SourceMaps.terrain(key)
        local detached = SourceMaps.terrain(key)
        detached.land_passable = not detached.land_passable
        same(SourceMaps.terrain(key), original)
        local position = {zone_id=descriptor.id, x=0, y=0, facing="down"}
        local policy = {sliceZones={[descriptor.id]=true}}
        local world = WorldDeltas.export()
        local before = assert(FieldTravelWorld.cell(position, world, policy))
        local tiles = {}
        for tileKey, tile in pairs(shared.tiles) do
            tiles[tileKey] = tile
        end
        local terrain = {}
        for field, value in pairs(shared.tiles[key].terrain) do
            terrain[field] = value
        end
        terrain.land_passable = not original.land_passable
        local replacement = {}
        for field, value in pairs(shared.tiles[key]) do
            replacement[field] = value
        end
        replacement.terrain = terrain
        tiles[key] = replacement
        local catalogue = {}
        for field, value in pairs(shared) do
            catalogue[field] = value
        end
        catalogue.tiles = tiles
        collectgarbage("collect")
        SourceMaps._withRecords({["data/sourceMapCache/compact.json"]=catalogue}, function()
            same(SourceMaps.terrain(key), terrain)
            local changed = assert(FieldTravelWorld.cell(position, world, policy))
            equal(changed.land_passable, not before.land_passable)
            SourceMaps._withRecords({}, function()
                same(SourceMaps.terrain(key), original)
                same(assert(FieldTravelWorld.cell(position, world, policy)), before)
            end)
            same(SourceMaps.terrain(key), terrain)
        end)
        same(SourceMaps.terrain(key), original)
        same(assert(FieldTravelWorld.cell(position, world, policy)), before)
    end)

    test("compatibility dispatch return values remain distinct without replacing event owners", function()
        local received
        local profiles = SourceMaps.legacyProfiles({
            dispatch = function(id)
                received = id
                return true
            end,
            questFlag = function() return false end,
            sourceFlag = function() return false end,
        })
        equal(profiles.viridian.options().dispatch("viridian"), nil)
        equal(received, "viridian")
        equal(profiles.pewter.options().dispatch("pewter"), true)
        equal(received, "pewter")
    end)

    test("unloaded validation allocates no native tiles or Zones for either region", function()
        scope(function(provider, registry, context)
            local ids = registry:maxID()
            equal(#provider:inventory(), #SourceMaps.names())
            for _, name in ipairs(SourceMaps.names()) do
                local entry = SourceMaps.entry(name)
                local location = { zone_id = entry.id, x = entry.spawn.x, y = entry.spawn.y, facing = "up" }
                same(provider:resolveLocation(location, provider:export(), context.sessionLocationPolicy), location)
            end
            equal(#provider:snapshot().cached, 0)
            equal(#zoneList, 0)
            equal(registry:maxID(), ids)
        end)
    end)

    test("compact warp projections match source arrivals without retaining full destination maps", function()
        for _, name in ipairs(SourceMaps.names("viridian")) do
            local definition = SourceMaps.padded(name)
            local projection = SourceMaps.destination(name)
            equal(projection.source_map_constant, definition.source_map_constant)
            same(projection.events.warps, definition.events.warps)
            for _, warp in ipairs(projection.events.warps) do
                for y = warp.y, math.min(warp.y + 1, definition.dimensions.cells[2] - 1) do
                    equal(projection.collision[y + 1][warp.x + 1], definition.collision[y + 1][warp.x + 1])
                end
            end
            equal(projection.grids, nil)
            equal(projection.tile_ids, nil)
            equal(projection.source_refs, nil)
        end
    end)

    test("provider installation and direct tile lookup never load unrelated full map definitions", function()
        scope(function(_, registry, context)
            local read = SourceMaps.record
            local loaded = {}
            SourceMaps.record = function(path)
                local name = path:match("^data/sourceMapCache/runtime%-(.+)%.json$")
                if name then
                    loaded[name] = (loaded[name] or 0) + 1
                end
                assert(not path:match("^data/viridianSlice/"), "runtime read original decoded map")
                return read(path)
            end
            local ok, problem = pcall(function()
                local provider = PewterWorld.createProvider(context, registry)
                equal(next(loaded), nil)
                equal(#provider:inventory(), #SourceMaps.names())
                equal(next(loaded), nil)
                local route = provider:ensure("kanto_route1")
                equal(loaded.Route1, 1)
                equal(registry:has("adapter:pewter:void"), false)
                route:setTile(10, 35, "adapter:pewter:void")
                equal(registry:has("adapter:pewter:void"), true)
                equal(loaded.Route1, 1)
                for name in pairs(loaded) do equal(name, "Route1") end
                provider:disposeCache()
            end)
            SourceMaps.record = read
            if not ok then error(problem, 0) end
        end)
    end)

    test("every production Zone matches immutable cell keys native grids collision and foot surfaces", function()
        scope(function(provider, registry)
            for _, name in ipairs(SourceMaps.names()) do
                local entry = SourceMaps.entry(name)
                -- The public padded() deep-copy of the raw city does not fit
                -- beside the registry once the walk reaches Route 23. The
                -- zone is built from the packed runtime definition.
                local definition = SourceMaps._runtimePadded(name)
                local surface = provider:surface(entry.id, provider:export())
                local zone = provider:ensure(entry.key)
                equal(zone.stableID, entry.id)
                same(zone.spawn, entry.spawn)
                equal(zone:isSliceReady(), true)
                for y = 0, entry.height - 1 do
                    for x = 0, entry.width - 1 do
                        local grid = definition.grids[definition.tile_ids[y + 1][x + 1]]
                        local actual = registry:entry(zone.tiles[y + 1][x + 1])
                        equal(actual.key, grid.stable_id)
                        same(actual.grid, grid.grid)
                        equal(zone.collision[y + 1][x + 1], surface.collision[y + 1][x + 1])
                        equal(zone:terrainAt(x, y).foot_tile, surface.feet[y + 1][x + 1])
                    end
                end
            end
            equal(#provider:snapshot().cached, 2)
        end)
    end)

    test("isolated facades match every live manifest map without touching live ownership or predicates", function()
        scope(function(provider)
            local before = provider:snapshot()
            local ledger = provider:export()
            local count, ids = #zoneList, WorldTiles:maxID()
            local sprites = playdate.graphics.sprite.spriteCount()
            local npcArt = {}
            for key, value in pairs(SpriteFactory.npc) do npcArt[key] = value end
            local createProvider, sliceInstall, pewterInstall = SourceMaps.createProvider, SliceSprites.install, PewterSprites.installFor
            local ensure, materialize, pin = ImportedMaps.ensure, ImportedMaps._ensure, ImportedMaps.pin
            local registered = {}
            for key, zone in pairs(zoneRegistry) do registered[key] = zone end
            local function forbidden() error("isolated construction invoked live preparation") end
            SourceMaps.createProvider, SliceSprites.install, PewterSprites.installFor = forbidden, forbidden, forbidden
            ImportedMaps.ensure, ImportedMaps._ensure, ImportedMaps.pin = forbidden, forbidden, forbidden
            local ok, problem = pcall(function()
                for _, name in ipairs(SourceMaps.names()) do
                    -- A strong set of every registry is a full tile catalogue
                    -- per map. Power Plant's zone then has no hole left. The
                    -- stamp proves the registry is fresh without retaining it.
                    collectgarbage("collect")
                    local isolated = PewterWorld.isolated(name)
                    assert(isolated.registry ~= WorldTiles and isolated.registry._isolatedProof == nil, "fresh registry required per isolated map")
                    isolated.registry._isolatedProof = true
                    same(isolated.spawn, SourceMaps.entry(name).spawn)
                    equal(isolated:isSliceReady(), true)
                    -- The stamp is the retained proof. The zone itself is a
                    -- full cell grid; drop it before the second build and the
                    -- snapshot compare, or the last house has no hole left.
                    isolated = nil
                    -- A second construction with rejecting readers detects any
                    -- eager evaluation of visibility/story predicates.
                    local profiles = SourceMaps.legacyProfiles({ dispatch = forbidden, questFlag = forbidden, sourceFlag = forbidden })
                    SourceMaps.createZone(name, profiles[SourceMaps.entry(name).profile], TileRegistry(), { isolatedCatalog = true })
                    collectgarbage("collect")
                    same(provider:snapshot(), before)
                    same(provider:export(), ledger)
                    equal(#zoneList, count)
                    for key, zone in pairs(zoneRegistry) do equal(zone, registered[key]) end
                    for key, zone in pairs(registered) do equal(zoneRegistry[key], zone) end
                    equal(WorldTiles:maxID(), ids)
                    equal(playdate.graphics.sprite.spriteCount(), sprites)
                    for key, value in pairs(SpriteFactory.npc) do equal(value, npcArt[key]) end
                    for key, value in pairs(npcArt) do equal(SpriteFactory.npc[key], value) end
                end
            end)
            SourceMaps.createProvider, SliceSprites.install, PewterSprites.installFor = createProvider, sliceInstall, pewterInstall
            ImportedMaps.ensure, ImportedMaps._ensure, ImportedMaps.pin = ensure, materialize, pin
            if not ok then error(problem, 0) end
            for _, name in ipairs(SourceMaps.names()) do
                local isolated = PewterWorld.isolated(name)
                local live = provider:ensure(SourceMaps.entry(name).key)
                equal(isolated.stableID, live.stableID)
                equal(isolated:exportDeltas().definition_revision, live:exportDeltas().definition_revision)
                equal(isolated.width, live.width)
                equal(isolated.height, live.height)
                same(isolated.doors, live.doors)
                same(isolated.encounters, live.encounters)
                same(isolated:getBindingIssues(), live:getBindingIssues())
                equal(#isolated.npcDefs, #live.npcDefs)
                for i, npc in ipairs(isolated.npcDefs) do
                    for key, value in pairs(npc) do
                        if type(value) ~= "function" then same(value, live.npcDefs[i][key]) end
                    end
                end
                for y = 0, isolated.height - 1 do
                    for x = 0, isolated.width - 1 do
                        equal(isolated.registry:key(isolated.tiles[y + 1][x + 1]), live.registry:key(live.tiles[y + 1][x + 1]))
                        equal(isolated.collision[y + 1][x + 1], live.collision[y + 1][x + 1])
                        same(isolated:terrainAt(x, y), live:terrainAt(x, y))
                        same(isolated:sourceEventsAt(x, y), live:sourceEventsAt(x, y))
                    end
                end
            end
        end)
    end)

    test("all construction facades read manifest defaults and preserve explicit compatibility options", function()
        local entry = SourceMaps.entry
        SourceMaps.entry = function(name)
            local result = entry(name)
            result.spawn = { x = result.spawn.x - 1, y = result.spawn.y - 1, facing = "left" }
            return result
        end
        local ok, problem = pcall(function()
            scope(function(provider)
                for _, name in ipairs(SourceMaps.names()) do
                    local expected = SourceMaps.entry(name).spawn
                    same(provider:ensure(SourceMaps.entry(name).key).spawn, expected)
                    same(PewterWorld.isolated(name).spawn, expected)
                    if SourceMaps.entry(name).profile == "viridian" then
                        local function forbidden() error("compatibility callback evaluated during construction") end
                        local options = { registry = TileRegistry(), dispatch = forbidden, questFlag = forbidden,
                            isolatedCatalog = true, terrainFixture = true }
                        local zone = KantoSlice.create(name, options)
                        same(zone.spawn, expected)
                        equal(zone.terrainFixture, true)
                        equal(zone.registry, options.registry)
                        equal(options.spawn, nil)
                        equal(options.sliceBindings, nil)
                        options.spawn = { x = expected.x, y = expected.y, facing = "right" }
                        local override = KantoSlice.create(name, options)
                        same(override.spawn, options.spawn)
                        override.spawn.x = -1
                        equal(options.spawn.x, expected.x)
                    end
                end
            end)
        end)
        SourceMaps.entry = entry
        if not ok then error(problem, 0) end
    end)

    test("Pewter descriptors retain prior data except declared museum and four Route2 openings", function()
        scope(function(provider)
            for _, original in pairs(assert(json.decodeFile("data/pewterSlice/compact.json")).maps) do
                local descriptor = provider:descriptor(original.id)
                for field, value in pairs(original) do
                    local expected = value
                    if field == "blocked" and original.id == "pokered:PEWTER_CITY" then
                        expected = GameSession._copy(expected)
                        for cell, id in pairs(expected) do
                            -- Museum doors, the Nidoran house, and the speech
                            -- house now bind installed maps.
                            if id == "pokered:PEWTER_CITY:warps:1" or id == "pokered:PEWTER_CITY:warps:2"
                                or id == "pokered:PEWTER_CITY:warps:4"
                                or id == "pokered:PEWTER_CITY:warps:6" then
                                expected[cell] = nil
                            end
                        end
                    end
                    if field == "blocked" and original.id == "pokered:ROUTE_2" then
                        -- These exact source warp cells now bind installed maps.
                        -- This is no approval of the changed collision diagnostic;
                        -- its protected-image approval gate remains open at root.
                        expected = GameSession._copy(expected)
                        local resolved <const> = {
                            ["193"] = "pokered:ROUTE_2:warps:1",
                            ["396"] = "pokered:ROUTE_2:warps:3",
                            ["717"] = "pokered:ROUTE_2:warps:4",
                            ["796"] = "pokered:ROUTE_2:warps:5",
                        }
                        local count = 0
                        for cell, id in pairs(resolved) do
                            equal(expected[cell], id)
                            equal(descriptor.blocked[cell], nil)
                            expected[cell] = nil
                            count = count + 1
                        end
                        equal(count, 4)
                    end
                    same(descriptor[field], expected)
                end
            end
        end)
    end)

    test("source elevators resolve only their recorded floor through the shared map pipeline", function()
        -- C preparation: exercise the two actual inert source surfaces and
        -- scripted elevator declarations through the existing private fixture.
        extensionScope(function(provider, _, context)
            for _, case in ipairs({{"SilphCo11F", 3}, {"SilphCo1F", 5}}) do
                local name, index = case[1], case[2]
                local event = SourceMaps.descriptor(name).warps[index]
                local spec = SourceMaps.warpSpec(name, event)
                equal(spec.status, "inert")
                equal(spec.source_event_id, event.id)
                equal(SourceMaps.cell(name, event.x, event.y).collision, 0)
                local zone = provider:ensure(SourceMaps.entry(name).key)
                equal(zone:getDoorAt(event.x, event.y), nil)
                equal(zone.collision[event.y + 1][event.x + 1], 0)
                local location = {zone_id=SourceMaps.entry(name).id, x=event.x, y=event.y, facing="up"}
                same(WorldDeltas.resolvePlayerLocation(location, WorldDeltas.export(), context.sessionLocationPolicy), location)
                local changed = GameSession._copy(event)
                changed.x = changed.x + 1
                rejects(function() SourceMaps.warpSpec(name, changed) end)
                local definition = SourceMaps._runtimePadded(name)
                local specs = SourceBindings.specs(name, definition, function() return false end)
                local options = {
                    dispatch = function() error("private binding cannot dispatch") end,
                    questFlag = function() return false end,
                    objectDefinition = function() return {} end,
                    hasEvent = function() return false end,
                }
                local plan = SourceBindings.prepare(definition, specs, options)
                equal(plan.bound[event.id], true)
                specs[definition.events.objects[1].id] = {status="inert"}
                rejects(function() SourceBindings.prepare(definition, specs, options) end)
                specs = SourceBindings.specs(name, definition, function() return false end)
                specs[event.id] = {status="bound"}
                rejects(function() SourceBindings.prepare(definition, specs, options) end)
            end
            for _, name in ipairs({"SilphCo3F", "SilphCo5F", "SilphCoElevator"}) do
                local descriptor = SourceMaps.descriptor(name)
                local zone = provider:ensure(SourceMaps.entry(name).key)
                for _, event in ipairs(descriptor.warps) do
                    local spec = SourceMaps.warpSpec(name, event)
                    if spec.status == "scripted" then
                        equal(SourceMaps.cell(name, event.x, event.y).collision, 0)
                        local door = assert(zone:getDoorAt(event.x, event.y))
                        equal(door.scripted, true)
                        equal(door.source_event_id, event.id)
                    end
                end
            end
        end)
        for _, owner in ipairs({RocketHideoutStory, SilphStoryWorld}) do
            local bindings = owner.elevatorBindings(nil)
            local sourceID, ingress = next(bindings)
            local sourceMap = assert(sourceID:match("^(pokered:[^:]+):warps:"))
            local cabin = assert(SourceMaps.nameForID(ingress.to))
            VermilionStoryFixture.withScene(cabin, {x=1, y=1}, function(context)
                local entry = SourceMaps.entry(cabin)
                local event = SourceMaps.descriptor(cabin).warps[1]
                equal(SourceMaps.warpSpec(cabin, event).status, "scripted")
                local door = {source_event_id=event.id, scripted=true}
                equal(SourceMaps.resolveScriptedWarp(context, door), nil)
                local before = context.session:rngData()
                local enter = owner.enterLift
                if not enter then
                    enter = SilphStoryWorld.enterLift
                end
                assert(enter(context.session, sourceMap))
                local resolved = assert(SourceMaps.resolveScriptedWarp(context, door))
                equal(resolved.to, SourceMaps.entry(assert(SourceMaps.nameForID(sourceMap))).key)
                equal(SourceMaps.cell(cabin, event.x, event.y).collision, 0)
                equal(entry.id, ingress.to)
                same(context.session:rngData(), before)
                if owner == SilphStoryWorld then
                    local floors = SilphStory.scenes().elevator
                    equal(#floors, 11)
                    for _, floor in ipairs(floors) do
                        assert(owner.selectFloor(context.session, floor.floor))
                        for _, exit in ipairs(SourceMaps.descriptor(cabin).warps) do
                            local target = assert(SourceMaps.resolveScriptedWarp(context,
                                {source_event_id=exit.id, scripted=true}))
                            local name = assert(SourceMaps.nameForID(floor.map_id))
                            equal(target.to, SourceMaps.entry(name).key)
                            equal(target.toX, floor.destination.x + SilphStory.padding(floor.map_id))
                            equal(target.toY, floor.destination.y)
                            same(context.session:rngData(), before)
                        end
                    end
                end
            end)
        end
    end)

    test("source door input checks land collision and leaves mansion rear stairs accessible", function()
        scope(function(provider, _, context)
            local world = WorldDeltas.export()
            local cases = {
                {"CeladonMansion1F", 5, "CeladonMansion2F", 4},
                {"CeladonMansion2F", 3, "CeladonMansion1F", 4},
                {"CeladonMansion2F", 4, "CeladonMansion3F", 6},
                {"CeladonMansion3F", 4, "CeladonMansion2F", 6},
                {"CeladonMansionRoof", 2, "CeladonMansion3F", 4},
            }
            for _, case in ipairs(cases) do
                local spec = SourceMaps.warpSpec(case[1], SourceMaps.descriptor(case[1]).warps[case[2]])
                equal(spec.status, "bound")
                equal(spec.target_name, case[3])
                equal(spec.toX, case[4])
                equal(spec.toY, 1)
                equal(spec.arrival_advance, 0)
                equal(spec.facing, "down")
                equal(spec.preserveFacing, false)
                equal(SourceMaps.cell(case[3], spec.toX, 2).collision, 1)
                local location = {zone_id=SourceMaps.entry(case[3]).id, x=spec.toX, y=1, facing="down"}
                same(FieldWorld.resolvePlayerLocation(location, world, context.sessionLocationPolicy), location)
                rejects(function()
                    FieldWorld.resolvePlayerLocation({zone_id=location.zone_id, x=location.x, y=2, facing="down"},
                        world, context.sessionLocationPolicy)
                end)
            end
            -- Actual ordinary cardinal movement reaches the next rear stair.
            for _, case in ipairs({{"CeladonMansion2F", 4, "right"}, {"CeladonMansion3F", 6, "left"}}) do
                local zone = provider:ensure(SourceMaps.entry(case[1]).key)
                local first = zone:movementRule(case[2], 1, case[3])
                equal(first.kind, "walk")
                local second = zone:movementRule(first.x, first.y, case[3])
                equal(second.kind, "walk")
                assert(zone:getDoorAt(second.x, second.y))
            end
            -- A normal accessible exterior door still advances one cell.
            local spec = SourceMaps.warpSpec("ViridianMart", SourceMaps.descriptor("ViridianMart").warps[1])
            equal(spec.status, "bound")
            equal(spec.to, SourceMaps.entry("ViridianCity").key)
            equal(spec.toX, 29)
            equal(spec.toY, 20)
            equal(spec.arrival_advance, 1)
            equal(spec.facing, "down")
            equal(SourceMaps.cell("ViridianCity", spec.toX, spec.toY).collision, 0)
        end)
    end)

    test("one ledger preserves evicted Viridian and Pewter changes across reset and reload", function()
        scope(function(provider, registry)
            local route1 = provider:ensure("kanto_route1")
            local route2 = provider:ensure("kanto_route2")
            route1:setTile(10, 35, "base:2")
            route2:setTile(8, 70, "base:2")
            local saved = WorldDeltas.export()
            equal(saved.zone_count, 2)
            provider:ensure("kanto_pewter_gym")
            provider:ensure("kanto_pewter_mart")
            equal(provider:owns(route2), false)
            rejects(function() route2:setTile(8, 70, "base:2") end)
            equal(provider:owns(route1), false)
            rejects(function() route1:setTile(10, 35, "base:2") end)
            route2 = provider:ensure("kanto_route2")
            equal(registry:key(route2.tiles[71][9]), "base:2")
            local undo = WorldDeltas.apply({ schema = 1, zone_count = 0, zones = {} })
            equal(provider:export().zone_count, 0)
            undo()
            same(WorldDeltas.export(), saved)
            provider:disposeCache()
            equal(zoneRegistry.kanto_route1, nil)
            route1 = provider:ensure("kanto_route1")
            equal(registry:key(route1.tiles[36][11]), "base:2")
            equal(zoneRegistry.kanto_route2, nil)
            route2 = provider:ensure("kanto_route2")
            equal(registry:key(route2.tiles[71][9]), "base:2")
        end)
    end)

    test("legacy Viridian sparse save records install through the unified provider", function()
        scope(function(provider)
            local zone = KantoSlice.create("Route1", {
                registry = TileRegistry(), dispatch = function() end, questFlag = function() return false end,
            })
            zone:setTile(10, 35, "base:2")
            local record = zone:exportDeltas()
            local world = { schema = 1, zone_count = 1, zones = { record } }
            same(provider:validate(world), world)
            provider:apply(world)
            local loaded = provider:ensure("kanto_route1")
            equal(loaded.registry:key(loaded.tiles[36][11]), "base:2")
        end)
    end)

    test("failed native view mutation preserves shared ledger tile keys and registry", function()
        scope(function(provider, registry)
            local zone = provider:ensure("kanto_route1")
            local key = registry:key(zone.tiles[36][11])
            local before = registry:maxID()
            local view = WorldView(zone, { attach = false })
            zone:attachView(view)
            local apply = view.applyTiles
            view.applyTiles = function() error("controlled source map view rejection") end
            local ok = pcall(zone.setTile, zone, 10, 35, "adapter:pewter:void")
            view.applyTiles = apply
            zone:detachView(view)
            view:dispose()
            equal(ok, false)
            equal(registry:key(zone.tiles[36][11]), key)
            equal(provider:export().zone_count, 0)
            equal(registry:maxID(), before)
        end)
    end)
    return report
end
