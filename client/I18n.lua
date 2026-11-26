-- Interface text for the Aseprite extension: English source strings and their
-- Traditional Chinese translations, plus the choice of language.
--
-- The language setting is "auto", "zh_Hant" or "en". "auto" follows
-- Aseprite's own interface language (Edit > Preferences > General > Language):
-- Traditional Chinese ("zh_Hant" in Aseprite 1.3) shows Chinese, every other
-- language shows English. Commands.lua loads this file once, when Aseprite
-- starts; menu names therefore change after a restart, dialogs immediately.

local M = {}

M.SETTINGS = { "auto", "zh_Hant", "en" }

M.ZH_HANT = {
    -- menus and dialog titles
    ["Pribambase Sync"] = "Pribambase 同步",
    ["Pribambase Settings..."] = "Pribambase 設定...",
    ["Pribambase Settings"] = "Pribambase 設定",
    -- settings dialog
    ["Connection"] = "連線",
    ["Server"] = "伺服器位址",
    ["Port"] = "連接埠",
    ["Remember Window Position"] = "記住視窗位置",
    ["Language"] = "語言",
    ["Automatic"] = "自動",
    ["Set animation and layer sync in the Pribambase Sync window."] = "動畫同步與分層同步可在「Pribambase 同步」視窗設定。",
    ["Menu names change after Aseprite restarts."] = "選單名稱會在重新啟動 Aseprite 後更新。",
    ["Defaults"] = "恢復預設值",
    ["Cancel"] = "取消",
    ["OK"] = "確定",
    -- version check
    ["Pribambase: Error"] = "Pribambase：錯誤",
    ["This version of Aseprite is not supported"] = "不支援目前的 Aseprite 版本",
    ["Current version:"] = "目前版本：",
    ["  Aseprite: %s"] = "  Aseprite：%s",
    ["  API: %s"] = "  API：%s",
    ["Required:"] = "最低需求：",
    ["  Aseprite: 1.3.18.6 or newer"] = "  Aseprite：1.3.18.6 或更新版本",
    ["  API: 41 or newer"] = "  API：41 或更新版本",
    ["WebSocket functionality is disabled in this Aseprite."] = "此 Aseprite 未啟用 WebSocket 連線功能。",
    ["If you compile it yourself, add -DENABLE_WEBSOCKET=ON to the CMake options."] = "若自行編譯，請在 CMake 選項加入 -DENABLE_WEBSOCKET=ON。",
    -- sync window
    ["Connecting..."] = "正在連線...",
    ["Reconnect"] = "重新連線",
    ["Full Sync"] = "重新完整同步",
    ["Animation"] = "動畫同步",
    ["Layers"] = "分層同步",
    ["Show UV"] = "顯示 UV",
    ["Add to Blendfile"] = "加入 Blender 檔案",
    ["X Stop"] = "X 停止同步",
    ["_ Hide"] = "_ 隱藏視窗",
    ["Add to Blender: Texture Name and Sync Mode"] = "加入 Blender：貼圖名稱與同步方式",
    -- statuses
    ["Connected to Blender"] = "已連線至 Blender",
    ["Waiting for Blender to report the protocol version..."] = "正在等候 Blender 回報通訊版本...",
    ["Connection lost, reconnecting..."] = "連線已中斷，正在重新連線...",
    ["Sync error: %s"] = "同步錯誤：%s",
    ["Synced %s"] = "已同步 %s",
    ["Press \"Add to Blendfile\" to link this document"] = "請按「加入 Blender 檔案」建立同步連結",
    ["UV auto update is off"] = "UV 自動更新已關閉",
    ["UV update failed, see the console for details"] = "UV 更新失敗，詳細原因請查看主控台",
    ["UV updated"] = "UV 已更新",
    ["UV paused: selection active, updates after deselecting"] = "UV 暫緩：選取中，取消選取後更新",
    ["UV paused: document busy, will retry"] = "UV 暫緩：文件忙碌，稍後更新",
    ["Update UV Reference Layer"] = "更新 UV 參考圖層",
    -- errors
    ["Animation data exceeds 256 MiB. Use a smaller size or fewer frames"] = "動畫資料超過 256 MiB，請縮小尺寸或減少影格",
    ["Layer sync only supports pixel layers. For sprites with tilemaps, turn off Layers and sync the flattened image"] = "分層同步只支援點陣圖層；含圖塊地圖的作品請關閉分層同步，改用合併影像同步",
    ["This Aseprite layer blend mode is not supported"] = "不支援此 Aseprite 圖層混合模式",
    ["Invalid pixel data for the UV reference layer"] = "UV 參考圖層的像素資料無效",
    ["Invalid image pixel data from Blender"] = "Blender 傳來的影像像素資料無效",
    ["Protocol version mismatch. Update Pribambase Modern in both Blender and Aseprite"] = "通訊版本不符，請更新 Blender 與 Aseprite 兩端的 Pribambase Modern 外掛",
    ["Unsupported message received. Update the extension in both Blender and Aseprite"] = "不支援收到的訊息，請更新 Blender 與 Aseprite 兩端的外掛",
}

local function normalize(code)
    local text = string.lower(tostring(code or ""))
    return (text:gsub("-", "_"))
end

-- Is an Aseprite language code Traditional Chinese? Aseprite 1.3 bundles
-- "zh_Hant"; third-party language packs may use region codes.
function M.is_traditional_chinese(code)
    local c = normalize(code)
    return c == "zh_hant" or c:find("^zh_hant_") ~= nil
        or c == "zh_tw" or c == "zh_hk" or c == "zh_mo"
end

-- Language to show for a setting ("auto", "zh_Hant", "en") and Aseprite's
-- interface language. Unknown settings behave like "auto".
function M.resolve(setting, app_language)
    local s = normalize(setting)
    if s == "zh_hant" then return "zh_Hant" end
    if s == "en" then return "en" end
    if M.is_traditional_chinese(app_language) then return "zh_Hant" end
    return "en"
end

-- Aseprite's interface language, or nil when it cannot be read.
function M.app_language()
    local ok, value = pcall(function() return app.preferences.general.language end)
    if ok then return value end
    return nil
end

M.current = "en"

function M.apply(setting)
    M.current = M.resolve(setting, M.app_language())
    return M.current
end

function M.tr(msg)
    if M.current == "zh_Hant" then
        return M.ZH_HANT[msg] or msg
    end
    return msg
end

return M
