-- game/story.lua — The opening questline (Gen 1 first minutes)
--
-- A tiny linear stage machine driven from the overworld's explore substate:
--
--   pre_oak     game starts in Red's bedroom; walking into the Route 1
--               grass strip triggers Oak's "Don't go out!" and a fade
--               into the lab
--   lab_greet   transient: set right before the fade; entering the lab
--               fires Oak's welcome speech
--   choose      A on a POKE BALL on the lab table picks the starter;
--               BLUE takes the counter pick
--   pre_rival   walking toward the lab exit makes BLUE challenge you
--   rival_fight transient: the scripted trainer battle is running
--   goodbye     back in the lab after the battle, BLUE taunts and leaves
--   done        free play (debug "Skip Intro" jumps straight here)
--
-- Stages are flipped BEFORE their dialog is pushed, so a trigger can never
-- fire twice while its own dialog overlay is up.

Story = {}
local boundContext
function Story.bind(game) boundContext=game end
function Story.currentContext() return boundContext end
function Story.get(game)
    game=game or boundContext
    return game and game.session:getIntro() or {stage="pre_oak"}
end
local function update(game,changes)
    local tuple=Story.get(game)
    for key,value in pairs(changes) do tuple[key]=value end
    assert(game.session:setIntro(tuple))
end
-- Authored map dialogue closures have a read-only view of the installed owner.
local fields={stage=true,starter=true,rivalStarter=true,rivalOutcome=true}
setmetatable(Story,{__index=function(_,key) if fields[key] then return Story.get()[key] end end,
    __newindex=function(t,key,value) assert(not fields[key],"Story fields are session-owned"); rawset(t,key,value) end})

local STARTER_LEVEL <const> = 5

local COUNTER <const> = {
    bulbasaur = "charmander",
    charmander = "squirtle",
    squirtle = "bulbasaur",
}

-- The three starter balls on Oak's table, imported lab coordinates.
-- Gen 1 left-to-right order: CHARMANDER, SQUIRTLE, BULBASAUR.
local PALLET_ID <const> = "pokered:PALLET_TOWN"
local LAB_ID <const> = "pokered:OAKS_LAB"
local LAB_KEY <const> = "kanto_oaks_lab"
local BALLS <const> = {
    { x = 7, y = 3, species = "charmander" },
    { x = 8, y = 3, species = "squirtle" },
    { x = 9, y = 3, species = "bulbasaur" },
}
local function zoneIs(id)
    return currentZone and currentZone.stableID == id
end

-- ------------------------------------------------------------
-- Oak's speech. engine/movie/oak_speech/oak_speech.asm OakSpeech
-- and data/text/text_2.asm _OakSpeechText1 through _OakSpeechText3.
-- Names come from the session. The fallback matches the codec default.
-- ------------------------------------------------------------

Story._names = setmetatable({}, {__mode = "k"})

-- One read for Oak's speech, the naming screen, and the continue box.
-- Lane E's codec patch is the title() return. This function does not
-- grow a second source when that return stops being RED / BLUE.
function Story.readName(game, who, field, fallback)
    local session = game and game.session
    local bag = session and Story._names[session]
    if bag and type(bag[who]) == "string" and bag[who] ~= "" then return bag[who] end
    if session and type(session.title) == "function" then
        local ok, title = pcall(session.title, session)
        if ok and type(title) == "table" and type(title[field]) == "string" and title[field] ~= "" then
            return title[field]
        end
    end
    return fallback
end

function Story.playerName(game)
    return Story.readName(game, "player", "playerName", "RED")
end

function Story.rivalName(game)
    return Story.readName(game, "rival", "rivalName", "BLUE")
end

function Story.remember(game, who, name)
    if who ~= "player" and who ~= "rival" then return false end
    if type(name) ~= "string" or name == "" then return false end
    local session = game and game.session
    if session then
        local bag = Story._names[session]
        if not bag then
            bag = {}
            Story._names[session] = bag
        end
        bag[who] = name
        local setter = who == "player" and session.setPlayerName or session.setRivalName
        if type(setter) == "function" then pcall(setter, session, name) end
    end
    return true
end

-- pokemonCodec.lua: NAME_LENGTH is 11 including the terminator, so 1 to 10
-- glyphs. constants/charmap.asm allows printable ASCII plus × ($f1), ♂ ($ef),
-- and ♀ ($f5).
function Story.storeNickname(mon, name)
    if not mon or type(name) ~= "string" or utf8.len(name) == nil then return false end
    local count = 0
    for _, code in utf8.codes(name) do
        if not ((code >= 32 and code <= 126) or code == 0x00D7 or code == 0x2642 or code == 0x2640) then
            return false
        end
        count = count + 1
    end
    if count < 1 or count > 10 then return false end
    mon.name = name
    return true
end

-- oak_speech.asm OakSpeech. The screen is cleared before each picture.
-- #MON is the é tile, not the letters POKEMON.
function Story.oakSteps()
    return {
        {kind = "text", source = "OakSpeechText1", pic = "oak", effect = "fade", lines = {
            "Hello there!",
            "Welcome to the",
            "world of POKéMON!",
            "My name is OAK!",
            "People call me",
            "the POKéMON PROF!",
        }},
        {kind = "text", source = "OakSpeechText2", pic = "nidorino", effect = "slide", cry = "nidorina", lines = {
            "This world is",
            "inhabited by",
            "creatures called",
            "POKéMON!",
            "For some people,",
            "POKéMON are",
            "pets. Others use",
            "them for fights.",
            "Myself...",
            "I study POKéMON",
            "as a profession.",
        }},
        {kind = "text", source = "IntroducePlayerText", pic = "player", effect = "slide", lines = {
            "First, what is",
            "your name?",
        }},
        {kind = "name", who = "player"},
        {kind = "text", source = "YourNameIsText", pic = "player", effect = "fade", lines = function(game)
            return {"Right! So your", "name is " .. Story.playerName(game) .. "!"}
        end},
        {kind = "text", source = "IntroduceRivalText", pic = "rival", effect = "fade", lines = {
            "This is my grand-",
            "son. He's been",
            "your rival since",
            "you were a baby.",
            "...Erm, what is",
            "his name again?",
        }},
        {kind = "name", who = "rival"},
        {kind = "text", source = "HisNameIsText", pic = "rival", effect = "fade", lines = function(game)
            return {"That's right! I", "remember now! His", "name is " .. Story.rivalName(game) .. "!"}
        end},
        {kind = "text", source = "OakSpeechText3", pic = "player", effect = "fade", lines = function(game)
            local player = Story.playerName(game)
            return {
                player .. "!",
                "Your very own",
                "POKéMON legend is",
                "about to unfold!",
                "A world of dreams",
                "and adventures",
                "with POKéMON",
                "awaits! Let's go!",
            }
        end},
    }
end

function Story.refreshOpeningLines(game)
    local lines = {}
    for _, step in ipairs(Story.oakSteps()) do
        if step.kind == "text" then
            local chunk = step.lines
            if type(chunk) == "function" then chunk = chunk(game) end
            for _, line in ipairs(chunk) do lines[#lines + 1] = line end
        end
    end
    Story.openingLines = lines
    return lines
end

local OAK_STOP <const> = {
    "OAK: Hey! Wait! Don't go out!",
    "It's unsafe! Wild POKEMON live in tall grass!",
    "You need your own POKEMON for your protection.",
    "I know! Here, come with me!",
}

function Story.labGreet(game)
    local player = Story.playerName(game)
    local rival = Story.rivalName(game)
    return {
        rival .. ": Gramps! I'm fed up with waiting!",
        "OAK: " .. rival .. "? Let me think... Oh, that's right, I told you to come! Just wait!",
        "Here, " .. player .. "! There are 3 POKEMON here.",
        "When I was young, I was a serious POKEMON trainer!",
        "In my old age, I have only 3 left, but you can have one! Choose!",
    }
end

function Story.rivalChallenge(game)
    return {
        Story.rivalName(game) .. ": Wait, " .. Story.playerName(game) .. "! Let's check out our POKEMON!",
        "Come on, I'll take you on!",
    }
end

function Story.goodbye(game, won)
    local rival = Story.rivalName(game)
    local player = Story.playerName(game)
    local first = won and (rival .. ": WHAT? Unbelievable! I picked the wrong POKEMON!")
        or (rival .. ": Yeah! Am I great or what?")
    return {
        first,
        "Okay! I'll make my POKEMON fight to toughen it up!",
        player .. "! Gramps! Smell you later!",
    }
end

-- ------------------------------------------------------------
-- Helpers
-- ------------------------------------------------------------

function Story.isActive(game)
    return Story.get(game).stage ~= "done"
end

-- New game: the questline starts in Red's bedroom
function Story.begin(game,seed)
    assert(game,"Story.begin requires GameContext")
    return game:beginNewSession(seed)
end

-- The imported balls are actors, not Pb tiles. Taking one removes that actor.
local function takeBall(game, species)
    if not game or not zoneIs(LAB_ID) or not game.npcManager then return end
    for _, ball in ipairs(BALLS) do
        if ball.species == species then
            local npc = game.npcManager:getNPCAt(ball.x, ball.y)
            if npc then game.npcManager:removeNPC(npc) end
        end
    end
end

-- Normal B2W2 Lv5 initialization yields the protected intro pairs:
-- Tackle/Growl, Scratch/Growl, or Tackle/Tail Whip. No special override.
local function starterPokemon(game, species, origin)
    local mon=assert(Specimen.createForSession(game.session,species,STARTER_LEVEL,origin or "starter",
        origin=="trainer" and Specimen.blueTrainerPolicy("authored:oaks_lab:npc:2") or nil))
    return mon
end

-- ------------------------------------------------------------
-- Triggers — called from ExploreSubstate:update every frame.
-- Returns true when it consumed the frame (pushed a dialog or
-- changed state); the caller must stop processing.
-- ------------------------------------------------------------

function Story.check(game, overworldState)
    if (game.session and game.session:introStage() or "pre_oak") == "done" then return false end
    -- Never re-trigger while a dialog/debug overlay already owns input
    if not game.machine:is("overworld") then return false end

    local player = game.player
    local stage = Story.get(game).stage

    -- Scene triggers: fire on BEING somewhere, not on a step
    if stage == "lab_greet" and zoneIs(LAB_ID) then
        update(game,{stage="choose"})
        game.machine:push("dialog", Story.labGreet(game))
        return true
    end

    if stage == "goodbye" and zoneIs(LAB_ID) then
        update(game,{stage="done"})
        local lines = Story.goodbye(game, Story.get(game).rivalOutcome)
        game.machine:push("dialog", lines, function()
            local blue = game.npcManager:findByName("BLUE")
            if blue then game.npcManager:removeNPC(blue) end
        end)
        return true
    end

    -- Step triggers: fire on landing on a tile
    if not (player and player.stepJustFinished) then return false end

    -- Oak stops you at the Route 1 grass strip and escorts you to the lab
    if stage == "pre_oak" and (zoneIs(PALLET_ID) or zoneIs("pallet_town"))
       and player.gridY <= 2 then
        game.machine:push("dialog", OAK_STOP, function()
            update(game,{stage="lab_greet"})
            -- Drop the player a clear tile below Oak so the two sprites
            -- don't stack into one tall figure
            overworldState.sub:change("doorWarp",
                { to = LAB_KEY, toX = 6, toY = 4, facing = "up" })
        end)
        return true
    end

    -- BLUE blocks the lab exit and challenges you
    if stage == "pre_rival" and zoneIs(LAB_ID)
       and player.gridY >= 8 then
        local session=game.session
        game.machine:push("dialog", Story.rivalChallenge(game), function()
            if game.session~=session or not Specimen.isActiveSession(session) or not game.machine:is("overworld") or not session:party():firstUsable() then return false,"stale-rival-creation" end
            local blue = game.npcManager:findByName("BLUE")
            local enemy = starterPokemon(game, Story.get(game).rivalStarter, "trainer")
            update(game,{stage="rival_fight"})
            assert(FieldBattle.start(game, game:getPlayerPokemon(), enemy, blue))
        end)
        return true
    end

    return false
end

-- A-press on a facing tile — called from ExploreSubstate:handleInput
-- before NPC interaction. Returns true if the press was consumed.
function Story.tryNameRater(game, fx, fy)
    if not NameRater.hooked() then return false end
    if type(currentZone) ~= "table" or type(currentZone.sourceEventsAt) ~= "function" then
        return false
    end
    if type(fx) ~= "number" or type(fy) ~= "number" or fx < 0 or fy < 0
        or fx >= currentZone.width or fy >= currentZone.height then
        return false
    end
    for _, event in ipairs(currentZone:sourceEventsAt(fx, fy)) do
        if event.id == NameRater.OBJECT then
            return NameRater.present(game) == true
        end
    end
    return false
end

function Story.tryInteract(game, fx, fy)
    if Story.tryNameRater(game, fx, fy) then return true end
    if Story.get(game).stage ~= "choose" or not zoneIs(LAB_ID) then
        return false
    end
    for _, ball in ipairs(BALLS) do
        if ball.x == fx and ball.y == fy and game.npcManager:getNPCAt(fx, fy) then
            Story.chooseStarter(game, ball.species)
            return true
        end
    end
    return false
end

function Story.chooseStarter(game, species)
    assert(COUNTER[species],"unknown starter")
    assert(game.session:party():count()==0,"starter requires an empty party")
    assert(game:recruit(starterPokemon(game, species)))
    assert(game.session:setIntro({stage="pre_rival",starter=species,rivalStarter=COUNTER[species]}))
    takeBall(game, species)
    takeBall(game, Story.get(game).rivalStarter)
    local mon = game:getPlayerPokemon()
    local speciesName = pokemonData[species].name
    game.machine:push("dialog", {
        "OAK: This POKEMON is really energetic!",
    }, function()
        -- naming_screen.asm AskName. Declining keeps the species name.
        Story.promptNickname(game, mon, speciesName, function()
            local rival = Story.rivalName(game)
            local player = Story.playerName(game)
            local got = mon and mon.name or speciesName
            game.machine:push("dialog", {
                player .. " received a " .. got .. "!",
                rival .. ": I'll take this one, then!",
                rival .. " received a " .. pokemonData[Story.get(game).rivalStarter].name .. "!",
            })
        end)
    end)
end

-- data/text/text_2.asm _DoYouWantToNicknameText. The first page closes on
-- cont, which places ▼. The second page closes on done, which does not,
-- and the YES/NO menu opens over that page.
function Story.nicknamePages(speciesName)
    local name = speciesName or "POKEMON"
    return {
        {text = "Do you want to\ngive a nickname", ending = "cont"},
        {text = "give a nickname\nto " .. name .. "?", ending = "done"},
    }
end

-- engine/items/item_effects.asm ItemUseBallText06, before ShowPokedexData.
function Story.caughtDexPages(speciesName)
    local name = speciesName or "POKEMON"
    return {
        {text = "New POKéDEX data\nwill be added for", ending = "cont"},
        {text = "will be added for\n" .. name .. "!", ending = "done"},
    }
end

-- Unpatched Dialog only accepts strings. The tile-font patch reads ending.
function Story.dialogLines(pages)
    if Dialog and Dialog.showsArrow then return pages end
    local lines = {}
    for index, page in ipairs(pages) do
        lines[index] = type(page) == "table" and page.text or page
    end
    return lines
end

function Story.promptNickname(game, mon, speciesName, done)
    local function finish()
        if done then done(mon and mon.name) end
    end
    if not game or not game.machine or not game.machine.get or not game.machine:get("naming") then
        finish()
        return false
    end
    local pages = Story.nicknamePages(speciesName)
    local last = pages[#pages]
    game.machine:push("dialog", Story.dialogLines(pages), function()
        game.machine:push("naming", {
            kind = "yesno",
            overlay = true,
            page = (Dialog and Dialog.showsArrow) and last or last.text,
            onDone = function(accepted)
                if not accepted then finish() return end
                game.machine:push("naming", {
                    kind = "mon",
                    speciesName = speciesName,
                    onDone = function(name)
                        if type(name) == "string" then Story.storeNickname(mon, name) end
                        finish()
                    end,
                })
            end,
        })
    end)
    return true
end

function Story.beginOakSpeech(game)
    Story._oak = {index = 1, game = game}
    if game and game.session then Story._names[game.session] = {} end
    Story.advanceOak(game)
end

function Story.advanceOak(game)
    local cursor = Story._oak
    if not cursor or cursor.game ~= game then return end
    local step = Story.oakSteps()[cursor.index]
    if not step then
        Story._oak = nil
        Story.refreshOpeningLines(game)
        return
    end
    cursor.index = cursor.index + 1
    if step.kind == "text" then
        local lines = step.lines
        if type(lines) == "function" then lines = lines(game) end
        if step.cry and type(KantoAudio) == "table" and type(KantoAudio.playCry) == "function" then
            pcall(KantoAudio.playCry, step.cry)
        end
        local function nextStep()
            Story.advanceOak(game)
        end
        if game.machine:get("oak") then
            game.machine:push("oak", {step = step, lines = lines, onDone = nextStep})
        else
            game.machine:push("dialog", lines, nextStep)
        end
    elseif step.kind == "name" then
        game.machine:push("naming", {
            kind = step.who,
            onDone = function(name)
                if type(name) == "string" then Story.remember(game, step.who, name) end
                Story.advanceOak(game)
            end,
        })
    end
end

-- Called by BattleState when any battle resolves
function Story.notifyBattleEnd(game,won,kind)
    if Story.get(game).stage == "rival_fight" then
        update(game,{rivalOutcome=won,stage="goodbye"})
    end
end

-- ------------------------------------------------------------
-- Debug / autopilot controls
-- ------------------------------------------------------------

-- Jump straight to free play (squirtle starter unless one was chosen)
function Story.skipIntro(game)
    local tuple=Story.get(game)
    local starter=tuple.starter or "squirtle"
    if not game:getPlayerPokemon() then assert(game:recruit(starterPokemon(game, starter))) end
    assert(game.session:setIntro({stage="done",starter=starter,rivalStarter=COUNTER[starter],rivalOutcome=tuple.rivalOutcome}))
    takeBall(game, starter); takeBall(game, COUNTER[starter])
end

function Story.resetIntro(game)
    return game:beginNewSession(RulesRNG.snapshot().seed)
end

Story.refreshOpeningLines(nil)
