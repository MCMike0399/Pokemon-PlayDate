-- Four physical synth voices, musical clock in source ticks; no gameplay state.
-- Scores and cries load on first play so importing this module stays small.

KantoSynth = {}

local sound <const> = playdate.sound
local tickSeconds <const> = 70224 / 4194304
local voices = {}
local layers = {}
local rendered = {}
local waveSamples = {}
local currentWave = nil
local master = nil
local serial = 0
-- A playing sound rejects a new one when its number is lower.
-- faint (1) therefore blocks menu (3); equal numbers replace.
local priorities <const> = {
    faint = 1,
    flute = 1,
    hit = 2,
    damage_normal = 2,
    damage_super = 2,
    damage_not_very = 2,
    arrow_tiles = 2,
    denied = 2,
    boulder = 2,
    text = 2,
    ledge = 2,
    healing_machine = 2,
    menu = 3,
    start_menu = 3,
    go_inside = 3,
    go_outside = 3,
    cut = 3,
    pc_on = 3,
    pc_off = 3,
    pc_enter = 3,
    pc_withdraw = 3,
    tink = 3,
    swap = 2,
    -- GetMoveSound copies these modifiers onto SFX_FAINT_FALL.
    faint_fall = 1,
    faint_fall_agility = 1,
    faint_fall_kinesis = 1,
    faint_fall_transform = 1,
    faint_fall_dizzy_punch = 1,
}

local function liveScoreNames()
    local names = {}
    for _, entry in pairs(layers) do
        if type(entry) == "table" and type(entry.name) == "string" and entry.name:sub(1, 4) ~= "cry:" then
            names[entry.name] = true
        end
    end
    return names
end

-- file.run builds the note tables on first play and KantoScores keeps them.
-- A map bed is hundreds of KiB. Main kept every score in one import. Head
-- loads them while zones are built, and the old beds were still live at the
-- next map, which is the out-of-memory on the cerulean and vermilion suites.
-- Drop every score the synth is not playing before the next file.run.
local function releaseIdleScores(keep)
    if type(KantoScores) ~= "table" then
        return
    end
    local live = liveScoreNames()
    if keep then
        live[keep] = true
    end
    for name in pairs(KantoScores) do
        if not live[name] then
            KantoScores[name] = nil
        end
    end
    collectgarbage("collect")
end

function KantoSynth.unloadAll()
    layers.music, layers.jingle, layers.sfx = nil, nil, nil
    if type(KantoScores) == "table" then
        for name in pairs(KantoScores) do
            KantoScores[name] = nil
        end
    end
    -- The packed-record decoder is a file.run target, same as a score.
    KantoPacked = nil
    collectgarbage("collect")
end

-- Move rows are named move_<key>. They are scores, not cue-table entries.
-- Asserting priorities[name] aborts the battle when a faint plays one.
local function sfxPriority(name)
    local known = priorities[name]
    if known then
        return known
    end
    if type(name) == "string" and name:sub(1, 5) == "move_" then
        return 2
    end
    return nil
end

local function packedApi()
    if not KantoPacked then
        playdate.file.run("audio/packed")
    end
    return KantoPacked
end

local function bindScore(score)
    if type(score) == "table" and (score.bin or score.packed or score.parts) then
        return packedApi().bind(score)
    end
    return score
end

local function noteCount(score)
    if score.notes then
        return #score.notes
    end
    return packedApi().count(score)
end

local function noteAt(score, index)
    if score.notes then
        return score.notes[index]
    end
    return packedApi().noteAt(score, index)
end

local function loadScoreChunk(path)
    -- file.run keeps the compiled pdz for the path after it returns. The note
    -- table is copied into KantoScores and later cleared, but that chunk stays
    -- for the rest of the session. load returns the function to us; dropping
    -- it after the decode leaves nothing for the next map to retain.
    local loader = playdate.file.load
    if type(loader) ~= "function" then
        playdate.file.run(path)
        return
    end
    local chunk = loader(path)
    if type(chunk) ~= "function" then
        error("missing score " .. path)
    end
    chunk()
end

local function ensureScore(name)
    if KantoScores and KantoScores[name] then
        return bindScore(KantoScores[name])
    end
    KantoScores = KantoScores or {}
    releaseIdleScores(name)
    -- import() is only legal while a pdz is loading, and pdc 3.1.2 treats a
    -- literal "audio/score/" prefix as a file request. The score pdz is loaded
    -- the first time that score plays, then the chunk is discarded.
    local loaded = pcall(loadScoreChunk, "audio/score/" .. name)
    local score = loaded and KantoScores[name]
    if not score then
        return nil
    end
    return bindScore(score)
end

local function init()
    if not KantoWaveforms then
        playdate.file.run("audio/routes")
    end
    if master then
        return
    end

    master = sound.channel.new()
    master:setVolume(0.22)

    for i = 1, 4 do
        local waveform = sound.kWaveSquare
        if i == 4 and sound.kWaveNoise then
            waveform = sound.kWaveNoise
        end
        voices[i] = sound.synth.new(waveform)
        master:addSource(voices[i])
    end
end

local function layer(name, now, score)
    score = score or ensureScore(name)
    if not score then
        return nil
    end
    serial = serial + 1
    local firstLoop = 1

    if score.loop then
        local count = noteCount(score)
        while firstLoop <= count do
            local note = noteAt(score, firstLoop)
            if not note or note[1] >= score.loop then
                break
            end
            firstLoop = firstLoop + 1
        end
        assert(firstLoop <= count, "empty score loop")
    end

    return {
        name = name,
        score = score,
        start = now,
        offset = 0,
        cursor = 1,
        active = {},
        firstLoop = firstLoop,
        serial = serial,
    }
end

local function advance(track, now)
    if not track then
        return
    end

    local score = track.score
    local tick = (now - track.start) / tickSeconds

    -- Fast-forward whole musical laps after sleep without replaying stale notes.
    if score.loop and tick - track.offset > score.ticks * 2 then
        local laps = math.floor(
            (tick - track.offset - score.ticks) / (score.ticks - score.loop)
        )
        track.offset = track.offset + laps * (score.ticks - score.loop)
        track.cursor = track.firstLoop
        track.active = {}
    end

    while true do
        local note = noteAt(score, track.cursor)
        if note and note[1] + track.offset <= tick then
            track.active[note[2]] = {
                note = note,
                finish = track.start + (track.offset + note[1] + note[3]) * tickSeconds,
                id = track.serial .. ":" .. track.offset .. ":" .. track.cursor,
                cry = score.holds ~= nil,
            }
            track.cursor = track.cursor + 1
        elseif tick >= score.ticks + track.offset then
            if not score.loop then
                return nil
            end
            track.offset = track.offset + score.ticks - score.loop
            track.cursor = track.firstLoop
        else
            break
        end
    end

    for i, active in pairs(track.active) do
        if now >= active.finish then
            track.active[i] = nil
        end
    end

    return track
end

local function choose(i, now)
    local cry = layers.cry
    if cry and now < cry.start + cry.score.holds[i] * tickSeconds then
        -- An owned rest suppresses the bed too, including the source wave mute.
        return cry.active[i]
    end
    if layers.sfx and layers.sfx.active[i] then
        return layers.sfx.active[i]
    end
    if i == 1 and layers.alarm and layers.alarm.active[i] then
        return layers.alarm.active[i]
    end

    local bed = layers.jingle or layers.music
    return bed and bed.active[i]
end

function KantoSynth.update(now)
    if not master then
        return
    end

    now = now or sound.getCurrentTime()
    for key, track in pairs(layers) do
        layers[key] = advance(track, now)
    end

    for i = 1, 4 do
        local active = choose(i, now)
        local id = active and active.id
        if rendered[i] ~= id then
            local synth = voices[i]
            synth:noteOff()
            rendered[i] = id

            if active then
                local note = active.note
                if i <= 2 then
                    synth:setParameter(1, note[6])
                elseif i == 3 then
                    local key = assert(note[8], "wave note has no source waveform")
                    if currentWave ~= key then
                        local sample = waveSamples[key]
                        if not sample then
                            local path = assert(KantoWaveforms[key], "unknown source waveform")
                            sample = assert(sound.sample.new(path), "source waveform could not load")
                            assert(sample:getFormat() == sound.kFormat16bitMono, "waveform must be PCM16 mono")
                            waveSamples[key] = sample
                        end
                        -- One cell is one complete source wave RAM cycle. The
                        -- wavetable oscillator takes Hz directly in playNote.
                        synth:setWavetable(sample, 32, 1)
                        synth:setParameter(1, 0)
                        currentWave = key
                    end
                end

                -- Source envelope pace is 64 Hz; SDK ADSR is the audible approximation.
                local pace = note[7] & 7
                local rising = (note[7] & 8) ~= 0
                local envelopeTime = 0
                if pace > 0 then
                    local envelopeSteps = note[7] >> 4
                    if rising then
                        envelopeSteps = 15 - envelopeSteps
                    end
                    envelopeTime = pace * envelopeSteps / 64
                end

                if i == 3 then
                    synth:setADSR(0, 0, 1, 0.002)
                elseif pace == 0 then
                    synth:setADSR(0, 0, 1, 0.002)
                elseif rising then
                    synth:setADSR(envelopeTime, 0, 1, 0.002)
                else
                    synth:setADSR(0, envelopeTime, 0, 0.002)
                end

                local pitch = note[4]
                if not active.cry then
                    pitch = math.max(20, math.min(16000, pitch))
                end
                assert(
                    synth:playNote(pitch, note[5], math.max(.001, active.finish - now)),
                    "Kanto synth note rejected"
                )
            end
        end
    end
end

function KantoSynth.music(name, keepJingle)
    init()
    -- Same bed: leave an in-progress jingle alone.
    if layers.music and layers.music.name == name then
        return
    end
    if not keepJingle then
        layers.jingle = nil
    end
    -- Drop the old bed before ensureScore so its note tables can be collected
    -- before the next score is built.
    layers.music = nil
    layers.music = name and layer(name, sound.getCurrentTime()) or nil
    KantoSynth.update()
end

function KantoSynth.jingle(name)
    init()
    local now = sound.getCurrentTime()
    layers.jingle = layer(name, now)
    KantoSynth.update(now)
    return true
end

function KantoSynth.jingling()
    return layers.jingle ~= nil
end

function KantoSynth.scoreTicks(name)
    return assert(ensureScore(name), "unknown Kanto score").ticks
end

function KantoSynth.sfx(name)
    init()
    local now = sound.getCurrentTime()
    layers.sfx = advance(layers.sfx, now)

    if name == "heal" then
        layers.jingle = layer(name, now)
    else
        -- No priority, or a score that did not load, returns false.
        -- Asserting here restarts the battle the moment a Pokémon faints.
        local priority = sfxPriority(name)
        if not priority then
            return false
        end
        local playing = layers.sfx and sfxPriority(layers.sfx.name)
        if playing and playing < priority then
            return false
        end
        local nextLayer = layer(name, now)
        if not nextLayer then
            return false
        end
        layers.sfx = nextLayer
    end

    KantoSynth.update(now)
    return true
end

function KantoSynth.cry(species)
    if not KantoCries then
        playdate.file.run("audio/cries")
    end
    local bed = layers.jingle or layers.music
    local family = bed and KantoCryMusicBanks[bed.name] or 1
    local score, reason = KantoCries.score(species, family)
    if not score then
        return false, reason
    end
    init()
    local now = sound.getCurrentTime()
    layers.cry = layer("cry:" .. species, now, score)
    KantoSynth.update(now)
    return true
end

function KantoSynth.lowHP(flag)
    init()
    if flag and not layers.alarm then
        layers.alarm = layer("alarm", sound.getCurrentTime())
    elseif not flag then
        layers.alarm = nil
    end
    KantoSynth.update()
end

function KantoSynth.stop()
    layers = {}
    rendered = {}
    for _, synth in ipairs(voices) do
        synth:stop()
    end
end
