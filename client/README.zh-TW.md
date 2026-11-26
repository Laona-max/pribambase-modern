# Pribambase Modern

[English](README.md)

在 Aseprite 畫像素貼圖，Blender 裡的模型同步顯示。Pribambase Modern 是以 lampysprites 的 [Pribambase](https://lampysprites.itch.io/pribambase) 2.6.1 為基礎、更新到 Blender 5 的修改版，**不是** Pribambase 官方版本；這個版本的問題請在這裡回報，不要找原作者。

**版本 2.9.0，測試版。**

## 安裝前請先確認

- **只支援 Apple 晶片的 Mac。** Blender 外掛內含編譯好的 Python 套件，只適用 Apple 晶片（arm64）的 macOS 與 Blender 內建的 Python 3.13。Windows、Linux、Intel Mac 或內建其他 Python 版本的 Blender 都無法安裝。
- **目前的測試範圍（只在 macOS）：** Blender 5.3.0 背景模式的自動離線測試，以及 Aseprite 1.3.18.6 批次模式的自動檢查。2.9.0 也在 Blender 5.3.0 與 Aseprite 1.3.18.6 視窗中手動實測過：中英文的面板與滑鼠提示、連線、新建畫布、像素同步（以填滿測試）、UV 參考與選取時延後更新、語言設定。開啟 .aseprite 原稿、動畫與分層同步、「清理精靈圖資料」尚未在這個版本手動實測。使用前請先存檔並保留備份。

## 需求

- Apple 晶片的 Mac
- Blender 5.2 或更新版本（已在 5.3.0 測試）
- Aseprite 1.3.18.6 或更新版本（腳本 API 41），需啟用 WebSocket 功能（官方版本已內建）

## 安裝

從發行頁下載兩個檔案，兩端都要安裝；兩端版本必須相同才能連線。

**Blender 外掛**：`Pribambase_Modern_2.9.0_Blender_macOS_arm64.zip`

1. 在 Blender 開啟 Edit › Preferences › Add-ons（編輯 › 偏好設定 › 附加元件）。
2. 按附加元件頁面右上角的選單，選 Install from Disk…（從磁碟安裝），選取這個 zip 檔（不要解壓縮）。
3. 勾選啟用 **Pribambase Modern**。

**Aseprite 擴充套件**：`Pribambase_Modern_2.9.0_Aseprite.aseprite-extension`

1. 按兩下檔案，或在 Aseprite 使用 Edit › Preferences › Extensions › Add Extension（中文介面的名稱可能略有不同）。
2. 確認安裝後重新啟動 Aseprite。

從舊版更新時，先移除舊的外掛與擴充套件，再安裝兩個新檔案，然後重新啟動 Blender 與 Aseprite。

## 連線

1. 在 Blender 的 3D 視窗按 N，開啟 **Pribambase** 分頁，在「同步」面板按「開始連線」。
2. 在 Aseprite 選「檔案 › Pribambase 同步」（英文介面為 File › Pribambase Sync，列在匯出相關命令旁），會開啟一個小的同步視窗。
3. 兩邊都會顯示已連線。兩端預設都用連接埠 34613；要更改時兩邊都要改（Blender：外掛偏好設定；Aseprite：「編輯 › Pribambase 設定...」）。

### Aseprite 的腳本確認

Aseprite 在擴充套件執行腳本前、以及腳本開啟網路連線前都會先詢問。Aseprite 的設定是全新的時候，第一次使用會看到兩個確認視窗：

1. **執行腳本**（英文介面為 Run Script）：「確定要執行下列腳本嗎？」，下方是擴充套件資料夾裡 `Sync.lua` 或 `Settings.lua` 的路徑。擴充套件是以執行這兩個腳本的方式開啟視窗，所以每次開啟「Pribambase 同步」或「Pribambase 設定...」都會出現。請按「執行」。
   - 勾「不再顯示此警告」會讓 Aseprite 對所有腳本都不再詢問，不只 Pribambase。要恢復時到「編輯 › 偏好設定 › 警告」勾回「當嘗試執行腳本時顯示警告」。
   - 對從未存檔的文件按「加入 Blender 檔案」後，可能也會出現同一個確認，但沒有腳本路徑。Pribambase 只是藉此更新分頁名稱，不會執行任何腳本，可以按「執行」。
2. **安全性**（英文介面為 Security）：「下列腳本：…/extensions/pribambase/Sync.lua 想要開啟一個 WebSocket 連線到 URL：http://localhost:34613」，在同步視窗連線時出現。請按「允許開啟連線」；按「停止腳本」會關閉同步視窗，不會連線。網址來自「Pribambase 設定」的伺服器與連接埠，預設是這台電腦上的 Blender（localhost，連接埠 34613）。
   - 勾「不再為此腳本顯示該特定警告」就足夠：Aseprite 會記住這個腳本可以開啟連線，之後不再詢問。Aseprite 是依腳本與存取種類記錄，不記網址，所以之後改了伺服器或連接埠也不會再問。
   - 「完全信任此腳本」不需要勾。勾了之後這個腳本可以不經詢問讀寫檔案、執行指令、開啟連線與載入外部函式庫（按鈕會變成「賦予腳本完整存取權限」）。Aseprite 以檔案路徑辨認腳本，之後放在同一路徑的檔案（包括擴充套件的新版本）也會沿用這份信任。

## 基本流程

1. 在 Blender 選取網格物件，選好要用的材質槽。
2. 在「Pribambase › 編輯」的「套用貼圖到物件」選擇來源：
   - 「使用 Blender 現有圖片…」：.blend 裡已有的圖片
   - 「選取磁碟圖片…」：一般圖片或 .ase／.aseprite 原稿
   - 「新建 Aseprite 畫布…」：在 Aseprite 建立新畫布（需要先連線）
3. 圖片會接到材質的底色（Base Color）與透明度（Alpha），不會更改 UV。勾「新增平面」會改成把圖片放在新平面上；勾「創建新材質球」會使用全新的基本材質。
4. 在 Aseprite 繪畫，Blender 會同步更新像素。

要繼續畫模型上已有的貼圖：選取模型，在「材質貼圖 → Aseprite」按貼圖名稱。

**UV 參考：** 在 Aseprite 同步視窗勾「顯示 UV」，會把模型的 UV 線放進一個參考圖層。Aseprite 有選取範圍時（例如正在旋轉選取內容），參考圖層會等待，取消選取後才更新。這是刻意的設計，避免干擾變形操作。

**動畫：** 在 Aseprite 同步視窗勾「動畫同步」（或在影像編輯器的「精靈圖」選單啟用），再到 Blender 選取物件，用「Pribambase › 動畫 › 設定動畫」以 UV 動畫播放精靈圖集。

**存檔：** Blender 與 Aseprite 要各自存檔。.blend 在 Blender 儲存，.aseprite 在 Aseprite 儲存；已連線或已同步都不代表兩邊已存檔。

## 介面語言

介面有英文與繁體中文。

- **Blender** 跟隨 Edit › Preferences › Interface › Language（介面語言）：繁體中文顯示中文，其他語言顯示英文，並遵守該處的翻譯選項（介面、工具提示、報告、新資料）。
- 「套用貼圖到物件」新建的平面與材質，命名方式與 Blender 自己的新資料相同：繁體中文且開啟「新資料」翻譯時加上「平面」「材質」字尾，否則用 Plane、Material。已經存在的資料不會改名。
- **Aseprite**：「編輯 › Pribambase 設定...」的「語言」。「自動」跟隨 Aseprite 本身的介面語言（繁體中文顯示中文，其他語言顯示英文）；也可以直接選「繁體中文」或「English」。對話框立即更新，選單名稱在重新啟動 Aseprite 後更新。

詳細說明：[使用說明.txt](使用說明.txt)（快速開始）與 [功能說明.txt](功能說明.txt)（每項功能）。

## 已知限制

- 只支援 Apple 晶片的 Mac 與 Blender 內建的 Python 3.13（見上方）。
- 「套用貼圖到物件」只處理作用中物件的目前材質槽與單張圖片。精靈圖集、分層同步的圖層圖片、UDIM 與影片要用原有的精靈圖流程。動畫同步與分層同步不能同時使用。
- 使用 .aseprite 原稿時可能先接上佔位圖片，等 Aseprite 傳回像素後才是真正的內容。
- 分層同步時，使用 HSL／HSV 混合模式的圖層在 Blender 的結果可能與 Aseprite 不同。
- Armory 引擎整合未在這個版本測試。
- 「清理精靈圖資料」（影像編輯器「精靈圖資訊」面板的垃圾桶）會刪除資料，使用前請先備份。

## 從原始碼建置

Blender 外掛的原始碼在 `pribambase/`，Aseprite 擴充套件在 `client/`。`python3 build.py` 會依 `dependency-lock.json` 檢查 `build-wheels/` 的套件、解壓到 `pribambase/vendor/`，再把兩個安裝檔與原始碼包寫到 `../outputs/Pribambase_Modern_<版本>/`。它會寫入原始碼資料夾的上一層，建議在複本中建置。

測試都用隔離的設定資料夾執行，不會動到你自己的設定：

```sh
BLENDER_USER_RESOURCES=<空的暫存資料夾> blender -b --factory-startup --python-exit-code 1 --python tests/blender_offline.py
ASEPRITE_USER_FOLDER=<空的暫存資料夾>/ aseprite -b --script-param client=client --script tests/aseprite_i18n.lua
```

Blender 測試需要先執行過一次 `build.py`（產生 `pribambase/vendor/`）。

## 與 Pribambase 2.6.1 的差異

這個版本由 Laona-max 於 2026 年 11 月修改，主要變更：

- 可在 Blender 5.2 以後的版本使用，內含 Apple 晶片與 Python 3.13 適用的原生套件。
- 兩端會確認通訊協定版本相同，因此不能與原版 Pribambase 的外掛或擴充套件混用。
- 「套用貼圖到物件」：把現有圖片、磁碟圖片或新的 Aseprite 畫布接到材質，也可以放在新平面上。原本的建立平面與像素材質工具已停用。
- Aseprite 有選取範圍或文件忙碌時，UV 參考層延後更新。
- 同步資料排隊並分批套用；修正「清理精靈圖資料」與 macOS 上的 UV 線寬。
- 移除像素格線工具。
- 兩端都提供英文與繁體中文介面。

詳細內容見 [CHANGELOG.md](CHANGELOG.md)。

## 授權與出處

- 原版 Pribambase 作者 lampysprites：<https://lampysprites.itch.io/pribambase>。原始碼檔案中的原作者著作權聲明均保留。
- Pribambase Modern 以 GNU 通用公共授權條款第 3 版散布，見 [LICENSE](LICENSE)。Blender 外掛與 Aseprite 擴充套件也各附一份 `COPYING`。
- 修改者：Laona-max。

Blender 外掛內含以下 Python 套件（授權檔案附在外掛的 `pribambase/vendor/` 中）：

| 套件 | 版本 | 授權 |
| --- | --- | --- |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT（內含 llhttp，MIT） |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| aiosignal | 1.4.0 | Apache-2.0 |
| attrs | 26.1.0 | MIT |
| frozenlist | 1.8.0 | Apache-2.0 |
| idna | 3.20 | BSD-3-Clause |
| multidict | 7.2.1 | Apache-2.0 |
| propcache | 0.5.4 | Apache-2.0 |
| yarl | 1.25.1 | Apache-2.0 |

## 回報問題

請到 <https://github.com/Laona-max/pribambase-modern/issues> 開 issue，附上 Blender 與 Aseprite 的版本、操作步驟，以及「同步」面板（按「詳細錯誤」）或 Aseprite 同步視窗顯示的錯誤。
