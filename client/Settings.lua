-- Copyright (c) 2021 lampysprites
-- 
-- Permission is hereby granted, free of charge, to any person obtaining a copy
-- of this software and associated documentation files (the "Software"), to deal
-- in the Software without restriction, including without limitation the rights
-- to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
-- copies of the Software, and to permit persons to whom the Software is
-- furnished to do so, subject to the following conditions:
-- 
-- The above copyright notice and this permission notice shall be included in all
-- copies or substantial portions of the Software.
-- 
-- THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
-- IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
-- FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
-- AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
-- LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
-- OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
-- SOFTWARE.

local tr = pribambase_i18n and pribambase_i18n.tr or function(s) return s end
local shown_language = pribambase_i18n and pribambase_i18n.current

-- language setting: stored value and the name shown in the list
local LANGUAGES = {
    { value="auto", label=tr("Automatic") },
    { value="zh_Hant", label="繁體中文" },
    { value="en", label="English" },
}

local function language_label(value)
    for _,item in ipairs(LANGUAGES) do
        if item.value == value then return item.label end
    end
    return LANGUAGES[1].label
end

local function language_value(label)
    for _,item in ipairs(LANGUAGES) do
        if item.label == label then return item.value end
    end
    return "auto"
end

local dlg = Dialog{title=tr("Pribambase Settings")}


local function restoreDefaults()
    -- we must modify the fields, assigning an `{}` will overwrite
    -- the reference to the plugin settings, and they won't be affected
    for key,_ in pairs(pribambase_settings) do
        pribambase_settings[key] = nil
    end

    for key,_ in pairs(pribambase_default_settings) do
        pribambase_settings[key] = pribambase_default_settings[key]
    end
    for _,key in ipairs({'host','port'}) do
        dlg:modify{id=key,text=pribambase_settings[key]}
    end
    dlg:modify{id='window_persistent',selected=pribambase_settings.window_persistent}
    dlg:modify{id='language',option=language_label(pribambase_settings.language)}
end


local function save()
    for _,key in ipairs({'host','port','window_persistent'}) do
        pribambase_settings[key] = dlg.data[key]
    end
    pribambase_settings.language = language_value(dlg.data.language)
    if pribambase_i18n then
        pribambase_i18n.apply(pribambase_settings.language)
        if pribambase_i18n.current ~= shown_language then
            app.alert(tr("Menu names change after Aseprite restarts."))
        end
    end
end


dlg:separator{text=tr("Connection")}
    :entry{id="host", label=tr("Server"), text=pribambase_settings.host}
    :entry{id="port", label=tr("Port"), text=pribambase_settings.port}
    :check{id="window_persistent", label=tr("Remember Window Position"), selected=pribambase_settings.window_persistent}
    :combobox{id="language", label=tr("Language"), option=language_label(pribambase_settings.language),
        options={LANGUAGES[1].label, LANGUAGES[2].label, LANGUAGES[3].label}}

    :separator{text="Pribambase Modern 2.9.0"}
    :label{text=tr("Set animation and layer sync in the Pribambase Sync window.")}

    :separator()
    :button{text=tr("Defaults"), onclick=restoreDefaults}
    :button{text=tr("Cancel"), focus=true}
    :button{text=tr("OK"), onclick=function() save() dlg:close() end}

    :show()
