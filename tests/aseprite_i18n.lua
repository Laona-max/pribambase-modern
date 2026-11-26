-- Language checks for the Aseprite extension (no Blender connection, no UI).
--
-- Run in Aseprite's batch mode with an isolated user folder, so your own
-- Aseprite settings are never read or written:
--
--   ASEPRITE_USER_FOLDER=<empty temp folder>/ aseprite -b \
--       --script-param client=<pribambase-modern>/client \
--       --script-param expect=en \
--       --script tests/aseprite_i18n.lua
--
-- Optional: expect=zh_Hant when the temp folder's aseprite.ini sets
-- "[general] language = zh_Hant", and extension=1 when the client folder is
-- also installed as <temp folder>/extensions/pribambase, to check that the
-- extension itself loaded the translations at startup.

local client = app.params.client
assert(client and client ~= "", "pass --script-param client=<path to client folder>")

local results = { pass = 0, fail = 0 }

local function case(name, fn)
    local ok, err = pcall(fn)
    if ok then
        results.pass = results.pass + 1
        print("PASS " .. name)
    else
        results.fail = results.fail + 1
        print("FAIL " .. name .. ": " .. tostring(err))
    end
end

local function read(name)
    local f = assert(io.open(app.fs.joinPath(client, name), "rb"))
    local text = f:read("a")
    f:close()
    return text
end

local I18n = dofile(app.fs.joinPath(client, "I18n.lua"))

case("resolve follows Aseprite in automatic mode", function()
    assert(I18n.resolve("auto", "zh_Hant") == "zh_Hant")
    assert(I18n.resolve("auto", "zh_Hans") == "en", "Simplified Chinese shows English")
    assert(I18n.resolve("auto", "en") == "en")
    assert(I18n.resolve("auto", "ja") == "en")
    assert(I18n.resolve("auto", nil) == "en", "unreadable language shows English")
    assert(I18n.resolve(nil, "zh_Hant") == "zh_Hant", "missing setting behaves like auto")
    assert(I18n.resolve("something", "zh_Hant") == "zh_Hant", "unknown setting behaves like auto")
end)

case("resolve accepts other Traditional Chinese codes", function()
    for _, code in ipairs({ "zh_Hant", "zh-Hant", "ZH_HANT", "zh_Hant_TW", "zh_TW", "zh-TW", "zh_HK", "zh_MO" }) do
        assert(I18n.resolve("auto", code) == "zh_Hant", code)
    end
    for _, code in ipairs({ "zh_Hans", "zh_CN", "zh", "zh_SG", "" }) do
        assert(I18n.resolve("auto", code) == "en", code)
    end
end)

case("manual setting overrides Aseprite", function()
    assert(I18n.resolve("zh_Hant", "en") == "zh_Hant")
    assert(I18n.resolve("en", "zh_Hant") == "en")
    assert(I18n.resolve("zh-hant", "en") == "zh_Hant")
end)

case("tr switches with the applied language", function()
    local saved = I18n.current
    I18n.current = "zh_Hant"
    assert(I18n.tr("Full Sync") == "重新完整同步")
    assert(I18n.tr("Sync error: %s"):format("x") == "同步錯誤：x")
    assert(I18n.tr("not in the table") == "not in the table")
    I18n.current = "en"
    assert(I18n.tr("Full Sync") == "Full Sync")
    I18n.current = saved
end)

case("apply reads Aseprite's interface language", function()
    local lang = I18n.app_language()
    assert(type(lang) == "string", "app.preferences.general.language is readable")
    assert(I18n.apply("auto") == I18n.resolve("auto", lang))
    assert(I18n.apply("en") == "en")
    assert(I18n.apply("zh_Hant") == "zh_Hant")
end)

if app.params.expect and app.params.expect ~= "" then
    case("automatic mode in this Aseprite gives " .. app.params.expect, function()
        assert(I18n.apply("auto") == app.params.expect, "got " .. tostring(I18n.current))
    end)
end

case("every translated string in the extension is in the table", function()
    local missing, used = {}, {}
    for _, name in ipairs({ "Commands.lua", "Settings.lua", "Sync.lua" }) do
        local source = read(name)
        for _, pattern in ipairs({ 'tr%("(.-)"%)', "tr%('(.-)'%)" }) do
            for msg in source:gmatch(pattern) do
                msg = msg:gsub('\\"', '"')
                used[msg] = true
                if not I18n.ZH_HANT[msg] then table.insert(missing, name .. ": " .. msg) end
            end
        end
    end
    assert(#missing == 0, table.concat(missing, "; "))
    local unused = {}
    for msg, _ in pairs(I18n.ZH_HANT) do
        if not used[msg] then table.insert(unused, msg) end
    end
    assert(#unused == 0, "unused: " .. table.concat(unused, "; "))
end)

case("no hard-coded Chinese outside the table", function()
    for _, name in ipairs({ "Commands.lua", "Settings.lua", "Sync.lua" }) do
        local n = 0
        for line in read(name):gmatch("[^\n]+") do
            n = n + 1
            local code = line:gsub("%-%-.*$", "")
            -- UTF-8 lead bytes of CJK characters and full-width punctuation
            if code:find("[\xE3-\xE9]") and not code:find("繁體中文", 1, true) then
                error(name .. ":" .. n .. ": " .. line)
            end
        end
    end
end)

case("format strings keep their placeholders", function()
    for en, zh in pairs(I18n.ZH_HANT) do
        local _, a = en:gsub("%%s", "")
        local _, b = zh:gsub("%%s", "")
        assert(a == b, en)
    end
end)

case("scripts compile", function()
    for _, name in ipairs({ "I18n.lua", "Commands.lua", "Settings.lua", "Sync.lua" }) do
        local chunk, err = loadfile(app.fs.joinPath(client, name))
        assert(chunk, name .. ": " .. tostring(err))
    end
end)

if app.params.extension == "1" then
    case("the installed extension loaded the translations at startup", function()
        assert(type(pribambase_i18n) == "table", "pribambase_i18n is missing")
        assert(type(pribambase_settings) == "table" or type(pribambase_settings) == "userdata", "init(plugin) did not run")
        local expected = app.params.expect ~= "" and app.params.expect or "en"
        assert(pribambase_i18n.current == expected, "got " .. tostring(pribambase_i18n.current))
        assert(pribambase_settings.language == "auto", "default language setting")
    end)
end

print(string.format("SUMMARY %d passed %d failed", results.pass, results.fail))
if results.fail > 0 then
    error("Aseprite i18n tests failed")
end
print("ALL_PRIBAMBASE_ASEPRITE_I18N_TESTS_PASSED")
