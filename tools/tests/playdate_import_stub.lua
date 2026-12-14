-- Host stand-in for Playdate import. Production builds do not load this file.
local loaded = {}

local function repo_root()
    local source = debug.getinfo(1, "S").source
    if source:sub(1, 1) == "@" then
        source = source:sub(2)
    end
    if source == "tools/tests/playdate_import_stub.lua" then
        return "."
    end
    local root = source:match("^(.*)/tools/tests/playdate_import_stub%.lua$")
    if root == nil or root == "" then
        error("playdate import stub could not find the repo root from " .. source)
    end
    return root
end

local ROOT = repo_root()

function import(name)
    if loaded[name] then
        return
    end
    loaded[name] = true
    local path = ROOT .. "/Source/" .. name .. ".lua"
    local chunk, problem = loadfile(path)
    if not chunk then
        loaded[name] = nil
        error(problem)
    end
    local ok, err = pcall(chunk)
    if not ok then
        loaded[name] = nil
        error(err)
    end
end
