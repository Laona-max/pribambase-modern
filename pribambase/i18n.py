"""Interface text: English source strings and their Traditional Chinese translations.

Every user-visible string in the add-on is written in English and translated
here. Blender shows the Chinese text when its interface language is zh_HANT
and the matching translation toggle in Preferences > Interface > Translation
(Interface, Tooltips, Reports) is on. Every other language shows English.

Labels use the add-on's own translation context, so Blender's built-in
catalog cannot replace them: its zh_HANT catalog translates "Size" as "大小",
while this add-on has always shown "尺寸". Tooltips and messages are also
registered in the default context, because Blender looks some of them up
there (for example the add-on description in Preferences).

Names of new data (a plane, a material) follow Blender's "New Data"
translation toggle at the moment the data is created, as Blender's own new data
does; existing data is never renamed. Identifiers stored in .blend files
(`sb_props`, `pribambase_frame`, `_pb_*` ...) are never translated.
"""

import bpy

CONTEXT = "Pribambase"
LOCALES = ("zh_HANT",)


def iface(msg: str) -> str:
    """Translate interface text (labels, buttons, titles)."""
    return bpy.app.translations.pgettext_iface(msg, CONTEXT)


def tip(msg: str) -> str:
    """Translate tooltip text."""
    return bpy.app.translations.pgettext_tip(msg, CONTEXT)


def rpt(msg: str) -> str:
    """Translate report and error text."""
    return bpy.app.translations.pgettext_rpt(msg, CONTEXT)


def data(msg: str) -> str:
    """Translate part of a new data name (follows the New Data translation toggle)."""
    return bpy.app.translations.pgettext_data(msg, CONTEXT)


def use_context(cls):
    """Give a class and the properties it names the add-on's translation context.

    Properties without a name or enum items keep Blender's default context, so
    their identifier-based label stays as Blender shows it.
    """
    if issubclass(cls, (bpy.types.Operator, bpy.types.Panel, bpy.types.Menu)):
        cls.bl_translation_context = CONTEXT
    for value in cls.__dict__.get('__annotations__', {}).values():
        keywords = getattr(value, 'keywords', None)
        if isinstance(keywords, dict) and type(value).__name__ == '_PropertyDeferred':
            if 'name' in keywords or 'items' in keywords:
                keywords.setdefault('translation_context', CONTEXT)
    return cls


# Labels: names, buttons, panel and menu titles, enum items, statuses.
# Registered in the add-on context only.
LABELS = (
    # Panels and menus
    ("Sync", "同步"),
    ("Edit", "編輯"),
    ("UV Style", "UV 顯示樣式"),
    ("Animation", "動畫"),
    ("Sprite", "精靈圖"),
    ("Sprite Info", "精靈圖資訊"),
    ("Open in Aseprite", "在 Aseprite 開啟貼圖"),
    # Connection
    ("Off", "已停止"),
    ("Connection failed", "連線失敗"),
    ("Waiting for Aseprite", "等待 Aseprite 連線"),
    ("Connected", "已連線"),
    ("Open Connection", "開始連線"),
    ("Close Connection", "停止連線"),
    ("Connect", "開始連線"),
    ("Stop", "停止連線"),
    ("Full Sync", "重新完整同步"),
    ("Update Texture List", "更新貼圖清單"),
    ("Pending updates: {}", "等待更新：{}"),
    ("Last sync: {}", "上次同步：{}"),
    ("Details", "詳細錯誤"),
    ("Launch Aseprite", "啟動 Aseprite"),
    ("Install Aseprite Extension", "安裝 Aseprite 擴充套件"),
    # Apply Texture to Object
    ("Apply Texture to Object", "套用貼圖到物件"),
    ("Apply Texture", "套用貼圖"),
    ("Select a mesh object first", "請先選取網格物件"),
    ("Active object: {}", "作用中物件：{}"),
    ("Material: {}", "材質：{}"),
    ("None, one will be created", "無，將自動建立"),
    ("Reference object: {}", "參考物件：{}"),
    ("Target object: {}", "目標物件：{}"),
    ("Current material: {}", "目前材質：{}"),
    ("Switch to Object Mode to add a plane", "新增平面需先切換到物件模式"),
    ("Use Existing Blender Image...", "使用 Blender 現有圖片…"),
    ("Choose Image File...", "選取磁碟圖片…"),
    ("New Aseprite Canvas...", "新建 Aseprite 畫布…"),
    ("Use Existing Blender Image", "使用 Blender 現有圖片"),
    ("Choose Image File", "選取磁碟圖片"),
    ("New Aseprite Canvas", "新建 Aseprite 畫布"),
    ("Existing Blender Image", "Blender 現有圖片"),
    ("Image File", "磁碟圖片"),
    ("New Canvas in Aseprite", "Aseprite 新畫布"),
    ("Choose an image or Aseprite source file", "選取圖片或 Aseprite 原稿"),
    ("Applies only to the new plane, at the 3D cursor", "只套用到新平面，位置在 3D 游標"),
    ("Uses a copy of the current material, or creates one if there is none", "使用目前材質副本；無材質則自動建立"),
    ("Base Color and Alpha will use the chosen image", "基底色與透明度會接到所選圖片"),
    ("Replaces the active material slot and keeps the others", "取代作用中材質槽，保留其他槽"),
    ("A shared material is copied; only this object changes", "共用材質會複製，僅處理此物件"),
    ("Add Plane", "新增平面"),
    ("New Material", "創建新材質球"),
    ("Image", "圖片"),
    ("Canvas Name", "畫布名稱"),
    ("Canvas Size", "畫布尺寸"),
    ("Plane Width", "平面寬度"),
    ("Material Textures → Aseprite", "材質貼圖 → Aseprite"),
    ("Select a model with a textured material", "請選取有貼圖材質的模型"),
    # Sprite menu and image editor
    ("New", "新增精靈圖"),
    ("Open...", "開啟精靈圖…"),
    ("Edit Copy", "編輯副本"),
    ("Replace...", "替換貼圖來源…"),
    ("Enable Animation", "啟用動畫同步"),
    ("Reload Sprites", "重新載入精靈圖"),
    ("Send UV (manual)", "手動傳送 UV"),
    ("Match Texture", "切換對應貼圖"),
    ("Choose a Texture of This Material", "選擇這個材質的貼圖"),
    ("Stub Sprite", "建立精靈圖佔位資料"),
    ("Purge", "清理精靈圖資料"),
    ("Remove:", "刪除項目："),
    ("No image", "尚未顯示圖片"),
    ("Sheet {} × {}, {} frames", "圖集 {} × {}，共 {} 格"),
    ("The main sprite of this spritesheet is missing: only the spritesheet can be removed",
     "找不到此圖集的主要精靈圖：只能刪除圖集"),
    ("Animations", "物件動畫設定"),
    ("Actions", "動畫動作"),
    ("Spritesheet Image", "精靈圖集圖片"),
    ("Sprite Image", "精靈圖預覽圖片"),
    ("Node Group", "節點群組"),
    ("Layer Images", "各圖層圖片"),
    # Animation
    ("Set Up Animation", "設定精靈圖動畫"),
    ("Animate", "設定動畫"),
    ("Remove Animation", "移除精靈圖動畫"),
    ("Tag Preview", "預覽標籤動作"),
    ("Cancel Action Preview", "取消動作預覽"),
    ("No synced animations", "尚無已同步的動畫"),
    ("No material", "物件尚無材質"),
    ("Driver curve not found", "找不到驅動器曲線"),
    ("UVWarp not found", "找不到 UV Warp 修改器"),
    ("Driver not found", "找不到驅動器"),
    ("Property not found", "找不到動畫影格屬性"),
    ("No animation set up", "尚未設定動畫"),
    ("Select a mesh", "請選取網格物件"),
    ("Frame", "影格"),
    ("Tag", "標籤"),
    ("UV Layer", "UV 圖層"),
    ("Update Image Nodes", "更新影像貼圖節點"),
    ("*Loop*", "*循環區段*"),
    ("*View*", "*目前畫面*"),
    # Internal operators (shown in the undo history)
    ("Update Image", "更新影像"),
    ("Update Image (Layers)", "更新分層影像"),
    ("Update Spritesheet", "更新精靈圖集"),
    ("Update Frame", "更新影格"),
    ("New Texture", "新增貼圖"),
    ("Report", "顯示訊息"),
    # Properties
    ("Name", "名稱"),
    ("Path", "路徑"),
    ("Size", "尺寸"),
    ("Color Mode", "色彩模式"),
    ("Indexed", "索引色"),
    ("Grayscale", "灰階"),
    ("Sync Animation", "動畫同步"),
    ("Sync Layers", "分層同步"),
    ("Relative Path", "相對路徑"),
    ("Resolution", "解析度"),
    ("Color", "顏色"),
    ("Line Color", "線條顏色"),
    ("Thickness", "線條粗細"),
    ("Last Sync Error", "上次同步錯誤"),
    ("Identifier", "檔案識別碼"),
    ("Action Preview", "動作預覽"),
    ("Update", "更新時機"),
    ("Always", "持續更新"),
    ("Image Editor", "影像編輯器顯示時"),
    ("Manual", "手動"),
    ("Relative Size", "相對尺寸"),
    ("Scale", "解析度倍率"),
    ("Generate Armory Sprites", "產生 Armory 精靈圖資料"),
    ("Sprite Path", "精靈圖路徑"),
    ("Spritesheet", "精靈圖集"),
    ("Frame Number", "影格索引"),
    ("Sync Flags", "同步選項"),
    ("All Frames", "所有影格"),
    ("Show UV", "顯示 UV"),
    ("Freshly Created", "新建待儲存"),
    ("Layer", "圖層"),
    ("Animation Length", "動畫長度"),
    ("Start", "起始影格"),
    ("Message Type", "訊息類型"),
    ("Message", "訊息"),
    # Preferences
    ("Aseprite Executable", "Aseprite 程式位置"),
    ("Port", "連接埠"),
    ("Only Local Connections", "僅允許本機連線"),
    ("UV Update Interval", "UV 更新間隔"),
    ("Layer Name", "UV 參考圖層名稱"),
    ("Sync Automatically", "自動同步 UV"),
    ("Round Fractional Frames", "影格時間取整數"),
    ("Add Fake Users", "保留未使用資料（假使用者）"),
    ("Save After Sync", "每次同步後儲存影像"),
    ("Settings", "設定"),
    ("Aseprite:", "Aseprite："),
    ("Executable", "程式位置"),
    ("Auto-detected", "自動偵測"),
    ("UV Map:", "UV 線稿："),
    ("Connection:", "連線："),
    ("Misc:", "其他："),
)


# Parts of the names given to new data. Registered in the add-on context only.
DATA_NAMES = (
    ("Plane", "平面"),
    ("Material", "材質"),
)


# Tooltips, reports and error messages.
# Registered in the add-on context and in the default context.
MESSAGES = (
    ("Paint pixel art textures in Aseprite for Blender, with texture, animation and UV reference sync",
     "使用 Aseprite 為 Blender 繪製像素貼圖，支援貼圖、動畫與 UV 參考同步"),
    ("Failed to register add-on keymap: {}", "無法註冊外掛快捷鍵：{}"),
    # Connection
    ("A server is already created at {}:{}", "連線服務已在 {}:{} 啟動"),
    ("Aseprite is not receiving updates. Reconnect", "Aseprite 未接收更新，請重新連線"),
    ("Another Aseprite connection is already in use", "已有一個 Aseprite 連線正在使用中"),
    ("UV sync: {}", "UV 同步：{}"),
    ("Begin accepting connections from Aseprite", "啟動 Blender 端的連線服務，等待 Aseprite 同步擴充功能連入"),
    ("Could not start the connection: {}", "無法啟動連線：{}"),
    ("Disconnect and stop accepting connections from Aseprite", "中斷目前連線，並停止接受 Aseprite 連入"),
    ("Update Aseprite about which textures are used in the blendfile", "通知 Aseprite 目前 .blend 檔案使用哪些貼圖"),
    ("Ask Aseprite to resend the full content of the linked document and update the UV reference layer",
     "要求 Aseprite 重新傳送目前已連結文件的完整內容，並更新 UV 參考圖層"),
    ("The sync queue is full. Finish the current busy operation, then press \"Full Sync\"",
     "同步佇列已滿，請完成目前的繁忙操作後按「重新完整同步」"),
    ("Open the folder with the bundled extension. Install it in Aseprite to connect with Blender",
     "開啟內附擴充套件的資料夾，將套件安裝至 Aseprite 後即可與 Blender 連線"),
    ("Opening '{}'...", "正在開啟「{}」……"),
    ("Launch Aseprite for texture painting and wait for it to connect", "啟動 Aseprite 並開始等待連線，以便繪製貼圖"),
    ("Please specify a valid path to Aseprite in the add-on preferences (on macOS, choose Aseprite.app).",
     "請先在外掛設定中指定有效的 Aseprite 程式位置（macOS 請選擇 Aseprite.app）。"),
    ("Choose the actual Aseprite.app application in the preferences", "請在偏好設定中選擇實際的 Aseprite.app 應用程式"),
    ("The selected application is not Aseprite", "所選的應用程式不是 Aseprite"),
    ("Aseprite is open. Choose File > Pribambase Sync in Aseprite first, then try again.",
     "Aseprite 已開啟。請先在 Aseprite 選擇 File（檔案）> Pribambase 同步，再重試此操作。"),
    # Sync messages
    ("Incomplete sync message", "同步訊息不完整"),
    ("Sync data exceeds the 256 MiB limit", "同步資料超過 256 MiB 的限制"),
    ("Too many frames, layers or tags", "影格、圖層或標籤數量過多"),
    ("The sync message has unexpected extra data. Update the add-on in both Blender and Aseprite",
     "同步訊息包含非預期的額外資料，請更新 Blender 與 Aseprite 兩端外掛"),
    ("Invalid sync message length or nesting", "同步訊息的長度或巢狀層數無效"),
    ("Unsupported sync message {}. Update the add-on in both Blender and Aseprite",
     "不支援的同步訊息 {}，請更新 Blender 與 Aseprite 兩端外掛"),
    ("Batch messages must be expanded before dispatch", "批次訊息必須先展開再派送"),
    ("Invalid RGBA image size", "RGBA 圖片尺寸無效"),
    ("Invalid animation size or current frame", "動畫尺寸或目前影格無效"),
    ("Invalid pixel data in animation frames", "動畫影格的像素資料無效"),
    ("The animation spritesheet exceeds the 256 MiB limit", "動畫圖集超過 256 MiB 的限制"),
    ("An animation needs at least one frame", "動畫至少需要一個影格"),
    ("Invalid layer size, or the required RGB layer data was not received", "圖層尺寸無效，或未收到所需的 RGB 圖層資料"),
    ("Invalid animation size", "動畫尺寸無效"),
    ("The animation exceeds the 256 MiB limit. Use smaller frames", "動畫超過 256 MiB 的限制，請縮小影格尺寸"),
    ("The full animation data is missing. Press \"Full Sync\"", "缺少動畫的完整基礎資料，請按「重新完整同步」"),
    ("Invalid incremental animation update", "動畫增量更新資料無效"),
    ("The full animation data is incomplete", "動畫的完整基礎資料不完整"),
    ("Invalid animation tag range", "動畫標籤範圍無效"),
    # Armory
    ("Sprite sheet \"{}\": variable framerate is not supported by Armory", "精靈圖集「{}」：Armory 不支援可變影格率"),
    ("Sprite action \"{}:{}\": Repeats are not supported by Armory", "精靈圖動作「{}:{}」：Armory 不支援重複播放次數"),
    ("Sprite action \"{}:{}\": Reverse flag is not supported by Armory", "精靈圖動作「{}:{}」：Armory 不支援倒播"),
    ("Sprite action \"{}:{}\": Ping-Pong flag is not supported by Armory", "精靈圖動作「{}:{}」：Armory 不支援來回播放"),
    ("Sprite action \"{}:{}\": Reverse Ping-Pong flag is not supported by Armory",
     "精靈圖動作「{}:{}」：Armory 不支援反向來回播放"),
    ("Failed to update Armory data. Make sure the add-on is enabled and set up.",
     "無法更新 Armory 資料。請確認已啟用並設定 Armory 外掛。"),
    # Sprite menu and image editor
    ("32-bit color with transparency. If not sure, pick this one", "32 位元彩色，含透明度；一般貼圖建議選用此模式"),
    ("Palettized image with arbitrary palette", "使用調色盤色票的圖片"),
    ("Palettized with 256 levels of gray", "使用 256 階灰階的圖片"),
    ("Show UV in Aseprite", "將 Blender 的 UV 線框傳送到 Aseprite 參考圖層，作為繪圖定位參考"),
    ("The size for the created UVMap. The image is scaled to the size of the sprite",
     "UV 參考圖層的像素尺寸；在 Aseprite 中會縮放至精靈圖大小"),
    ("Color to draw the UVs with", "UV 線框的顏色與透明度"),
    ("Thickness of the UV map lines at its original resolution", "UV 線框在原始解析度下的線寬（像素）"),
    ("The UV reference layer exceeds the 8192 × 8192 pixel area limit", "UV 參考圖層超過 8192 × 8192 像素的總面積限制"),
    ("Set up a texture from a file using Aseprite", "選取圖片或 Aseprite 原稿，在 Aseprite 開啟並建立 Blender 同步貼圖"),
    ("Select the file relative to blend file", "以目前 .blend 檔案為基準儲存相對路徑"),
    ("If checked, sync the entire animation to Blender as a spritesheet image; if not, only send the current "
     "frame. Same as the Animation switch in Aseprite's sync popup",
     "啟用後將整段動畫同步為精靈圖集；關閉時只同步目前影格。對應 Aseprite 同步視窗的「動畫同步」"),
    ("If checked, sync layers to Blender separately, and generate a node group to combine them; otherwise, "
     "sync the flattened sprite to a single image. Same as the Layers switch in Aseprite's sync popup",
     "啟用後各圖層分別同步為圖片，並建立合成節點群組；關閉時同步合併後的單張圖片。對應 Aseprite 同步視窗的「分層同步」"),
    ("Prepare placeholder sprite that awaits data from Aseprite later. Does not require a connection",
     "先建立精靈圖佔位資料，之後再從 Aseprite 接收圖片；此步驟不需要連線"),
    ("Datablock name. Shall not be empty", "資料區塊名稱，不可空白"),
    ("Sprite filepath or identifier. Shall not be empty", "精靈圖檔案路徑或識別名稱，不可空白"),
    ("Set up a new texture using Aseprite", "在 Aseprite 建立新畫布，並建立對應的 Blender 同步貼圖"),
    ("Name of the texture. It will also be displayed on the tab in Aseprite until you save the file",
     "貼圖名稱；儲存原稿前，也會顯示在 Aseprite 的文件分頁上"),
    ("Size of the created canvas", "新畫布的寬度與高度（像素）"),
    ("Color mode of the created sprite", "新精靈圖使用的色彩模式"),
    ("The sprite must have a name", "請輸入精靈圖名稱"),
    ("Show the material texture of the selected object or faces. Prefers the active Image Texture node "
     "and does not need Aseprite",
     "顯示所選模型／面的材質貼圖；優先使用啟用的圖片節點，不需要連接 Aseprite"),
    ("This material has several textures. Press \"Match Texture\" to choose one",
     "這個材質有多張貼圖，請按「切換對應貼圖」選擇"),
    ("The material of the selected object or faces has no image texture", "所選模型／面的材質沒有圖片貼圖"),
    ("Cannot find the source document of this layer. Open the original Aseprite file",
     "找不到這個圖層的來源文件，請開啟原始 Aseprite 檔案"),
    ("Only single images are supported here. Export movies, UDIM tiles and render results as images first",
     "此入口支援單張圖片；影片、UDIM 和算圖結果請先匯出圖片"),
    ("Cannot find the animation or layer source file. Fix the sprite source path first, so that more than a "
     "single preview image opens",
     "找不到動畫／圖層原稿；請先修正精靈圖來源路徑，以免只開啟單張預覽圖"),
    ("This texture has no readable pixels and its source image cannot be found", "這張貼圖沒有可讀取的像素，且找不到來源圖片"),
    ("The texture exceeds the sync size limit", "貼圖超過同步大小限制"),
    ("The pixel format of this texture cannot be converted to RGBA", "此貼圖的像素格式無法轉為 RGBA"),
    ("The source file is not at its recorded path. Opened the pixels stored in Blender instead",
     "來源檔案不在原路徑，已開啟 Blender 內保存的像素"),
    ("Open the chosen material texture or the current image in Aseprite, linked back to the same Blender texture",
     "開啟所選材質貼圖或目前圖片，並連結回同一張 Blender 貼圖"),
    ("Choose the material texture to open in the Pribambase panel", "請在 Pribambase 面板中選擇要開啟的材質貼圖"),
    ("Open copy of the image in a new file in Aseprite, without syncing",
     "將目前圖片複製為 Aseprite 新文件；副本不會同步回原本的 Blender 貼圖"),
    ("Erase sprite-related data created by the add-on: animation setups, actions, spritesheets or layer "
     "images. Save a backup first",
     "刪除此外掛建立的精靈圖相關資料，可選擇移除動畫、動作、圖集或圖層圖片；請先另存備份"),
    ("Remove animations that use the sprite (UVWarp modifier, object property, and drivers)",
     "移除使用此精靈圖的 UV Warp 修改器、物件影格屬性及驅動器"),
    ("Remove generated actions and keyframes for the sprite", "刪除為此精靈圖產生的動作與關鍵影格"),
    ("Remove spritesheet image", "刪除整段動畫使用的精靈圖集圖片"),
    ("Remove 'view' image. All relations to other pieces of data will be erased, so data left unchecked "
     "may have to be removed by hand later",
     "刪除目前影格的預覽圖片，並失去與其他資料的關聯；這次保留的相關資料之後可能必須手動刪除"),
    ("Remove node group of the sprite. All relations to other pieces of data will be erased, so data left "
     "unchecked may have to be removed by hand later",
     "刪除精靈圖的合成節點群組，並失去與其他資料的關聯；這次保留的相關資料之後可能必須手動刪除"),
    ("Remove images used for separate layers", "刪除分層同步產生的各圖層圖片"),
    ("Select a sprite, spritesheet or layer image in the Image Editor in Texture Paint mode",
     "請在紋理繪製模式的圖像編輯器選取精靈圖、圖集或圖層圖片"),
    ("The selected layer image no longer exists", "所選圖層圖片已不存在"),
    ("The selected sprite no longer exists", "所選精靈圖已不存在"),
    ("The main sprite of this spritesheet is missing, so animation setups and actions were skipped. "
     "They may have to be removed by hand",
     "找不到此圖集的主要精靈圖，已略過物件動畫設定與動作；這些資料可能需要手動刪除"),
    ("Purged: object animations {}, actions {}, images {}, node groups {}",
     "已清理：物件動畫 {}、動作 {}、圖片 {}、節點群組 {}"),
    ("Replace current texture with a file using Aseprite. The update may overwrite the current texture",
     "以另一個圖片或 Aseprite 原稿取代目前貼圖的同步來源，更新後可能覆蓋目前貼圖內容"),
    ("Mark the image as animated, same as checking Animation in the Aseprite sync popup. Objects still "
     "need Set Up Animation",
     "將此圖片切換為整段動畫同步；等同啟用 Aseprite 同步視窗的「動畫同步」，仍需為物件設定動畫"),
    ("Update data for all sprite textures from their original files. Files on disk may differ from "
     "unsaved edits",
     "從磁碟上的來源檔重新讀取所有精靈圖貼圖；磁碟上的內容可能與尚未儲存的編輯不同"),
    # Apply Texture to Object
    ("Connect an image to the material in the active object's current material slot. Can instead apply "
     "it only to a new plane, or create a new material",
     "將圖片接入作用中物件目前材質槽的材質；可改為只套用到新增的平面，或創建新材質球"),
    ("Create a new Aseprite canvas and connect its image to Base Color and Alpha of the active object's material",
     "新建 Aseprite 畫布，將對應圖片接到作用中物件材質的基底色與透明度"),
    ("Choose an image file or Aseprite source file and connect it to Base Color and Alpha of the active "
     "object's material",
     "選取磁碟圖片或 Aseprite 原稿，將圖片接到作用中物件材質的基底色與透明度"),
    ("Choose an image already in Blender and connect it to Base Color and Alpha of the active object's material",
     "選擇 Blender 已有圖片，將它接到作用中物件材質的基底色與透明度"),
    ("Width and height of the new Aseprite canvas, in pixels", "新 Aseprite 畫布的寬度與高度（像素）"),
    ("Create a separate plane and apply the texture only to it. The original object's texture and "
     "geometry stay unchanged",
     "建立獨立平面並只套用到新平面；不更改原物件的貼圖與幾何"),
    ("Use a new basic material. When off, the current material is kept (copied if it is shared), or one "
     "is created if there is none",
     "使用全新基本材質；關閉時沿用目前材質，無材質則自動建立，共用材質則使用副本"),
    ("Width of the new plane. The height follows the image proportions; the plane is placed at the 3D "
     "cursor, facing the Front view",
     "新平面的寬度；高度依圖片比例計算，位置在 3D 游標，正面朝向前視圖"),
    ("Only create a new plane and apply the texture to it. The original object's texture and geometry "
     "stay unchanged",
     "只建立並套用到新平面，不更改原物件的貼圖與幾何"),
    ("Use a new basic material. When off, the current material is used, or one is created if there is none",
     "使用全新基本材質；未勾選則使用目前材質，無材質時自動建立"),
    ("Select the mesh object that should use the texture first", "請先選取要使用貼圖的網格物件"),
    ("Switch to Object Mode or mesh Edit Mode", "請切換到物件模式或網格編輯模式"),
    ("A different Blender file is open now. Start Apply Texture again", "目前已切換 Blender 檔案，請重新開啟套用貼圖功能"),
    ("The originally selected object no longer exists. Select it again", "原先選取的物件已不存在，請重新選取"),
    ("The originally selected mesh object is not in the current view layer. Select it again",
     "原先選取的網格物件不在目前檢視層，請重新選取"),
    ("Adding a separate plane needs Object Mode. Press Tab to leave Edit Mode first",
     "新增獨立平面需要物件模式，請先按 Tab 離開編輯模式"),
    ("This object cannot be edited directly. Make an editable local object first",
     "這個物件不可直接編輯，請先建立可編輯的本機物件"),
    ("This mesh is shared by several objects. Switch to Object Mode first so that a separate material "
     "slot can be created",
     "此網格由多個物件共用，請先切換到物件模式以建立獨立材質槽"),
    ("The target object changed. Start Apply Texture again", "目標物件已改變，請重新開啟套用貼圖功能"),
    ("Connected \"{}\" to the material of \"{}\"", "已將「{}」接入「{}」的材質"),
    ("Connected \"{}\" to the material of \"{}\"; waiting for pixels from Aseprite",
     "已將「{}」接入「{}」的材質；正在等待 Aseprite 回傳像素"),
    ("The texture is connected, but this object has no UVs yet. Unwrap it to place the image",
     "貼圖已接入材質；此物件尚無 UV，請先展開 UV 才能定位圖片"),
    ("Could not apply the texture: {}", "無法套用貼圖：{}"),
    ("Could not apply the texture: {}; problems while restoring data: {}", "無法套用貼圖：{}；回復資料時發生問題：{}"),
    (", ", "、"),
    ("The material created this time is still in use, so it was kept instead of being deleted",
     "本次建立的材質仍被使用，已保留該材質而未強制刪除"),
    ("The current material has no single Principled BSDF to connect to. Check \"New Material\", or tidy "
     "up the Surface links of the current material first",
     "目前材質無法唯一判斷要接入的 Principled BSDF，請勾選「創建新材質球」，或先整理目前材質的表面接線"),
    ("The material is missing a required socket: {}", "材質缺少必要的接點：{}"),
    ("Choose the image to apply first", "請先選擇要套用的圖片"),
    ("{}; an error occurred while restoring the material: {}", "{}；回復材質時發生錯誤：{}"),
    ("The texture size must be two integers (width, height)", "貼圖尺寸必須是兩個整數（寬度、高度）"),
    ("Texture width and height must be between 1 and 65535 pixels", "貼圖的寬度與高度必須介於 1 到 65535 像素"),
    ("The texture exceeds the 256 MiB sync size limit. Use a smaller canvas", "貼圖超過 256 MiB 的同步大小限制，請縮小畫布尺寸"),
    ("Please choose an image or Aseprite source file", "請選擇圖片或 Aseprite 原稿檔案"),
    ("Choose the image to use first", "請先選擇要使用的圖片"),
    ("Only single images are supported. Export movies, UDIM tiles and render results as ordinary images first",
     "僅支援單張圖片；影片、UDIM 和算圖結果請先匯出為一般圖片"),
    ("This image belongs to an animation or layer sync. Choose an ordinary single image; the existing sync "
     "setup is kept",
     "這張圖片屬於動畫或分層同步；請改選一般單張圖片，保留原有同步設定"),
    ("This file already uses layer sync. Choose an ordinary single image; the existing layer setup is not changed",
     "此檔案已使用分層同步，請改選一般單張圖片；原有圖層設定不會變更"),
    ("Could not read the Aseprite canvas size: {}", "無法讀取 Aseprite 畫布尺寸：{}"),
    ("Not connected to Aseprite, so the texture was not applied. Open Pribambase Sync and try again",
     "尚未連線至 Aseprite，已取消套用貼圖；請開啟 Pribambase 同步後重試"),
    ("The Aseprite connection was lost; the texture was not applied", "Aseprite 連線已中斷，尚未套用貼圖"),
    ("The Aseprite connection was lost; cannot tell whether the open request is still waiting to be sent",
     "Aseprite 連線已中斷；無法確認開圖請求是否仍在等候傳送"),
    ("The chosen file cannot be found. Choose the image or Aseprite source file again",
     "找不到所選檔案，請重新選擇圖片或 Aseprite 原稿"),
    ("Could not read the Aseprite source file: {}", "無法讀取 Aseprite 原稿：{}"),
    ("The sync path of the source file does not match, so the texture was not applied",
     "原稿的同步識別路徑不一致，已取消套用貼圖"),
    ("Enter a name for the new canvas", "請輸入新畫布名稱"),
    ("Unsupported color mode. Choose RGBA, Indexed or Grayscale", "不支援的色彩模式；請選擇 RGBA、索引色或灰階"),
    ("The new canvas name conflicts with an existing sync source. Use another name",
     "新畫布名稱與既有同步來源衝突，請使用其他名稱"),
    ("Unsupported texture source. Choose an existing image, a file or a new canvas",
     "不支援的貼圖來源；請選擇現有圖片、檔案或新畫布"),
    # Animation
    ("Lock timeline preview range to selected tag action", "將時間軸預覽範圍鎖定為選取標籤動作的長度"),
    ("Stop locking timeline preview range to action length", "解除依動作長度鎖定的時間軸預覽範圍"),
    ("Set up spritesheet UV animation for this object. Does not assign materials or textures",
     "為物件設定精靈圖集的 UV 動畫；不會自動建立或指定材質與貼圖"),
    ("UV layer that transforms apply to", "套用動畫位移的 UV 圖層"),
    ("Replace the image with the spritesheet in Image Texture nodes of the object's active material. "
     "A shared material is copied first",
     "將物件作用中材質裡對應的影像貼圖節點改用精靈圖集；若材質共用，會先建立副本"),
    ("Sprite to use. Only sprites with animation sync are available", "要使用的精靈圖；清單僅包含已啟用動畫同步的精靈圖"),
    ("No sprite selected", "尚未選擇精靈圖"),
    ("No animated sprites in the current blendfile", "目前 .blend 檔案中沒有已啟用動畫同步的精靈圖"),
    ("The object must have at least one UV map", "物件至少需要一組 UV 貼圖"),
    ("Remove modifier, drivers, and custom property created by spritesheet UV animation",
     "移除精靈圖集 UV 動畫建立的修改器、驅動器與自訂屬性"),
    ("Playback section in Aseprite", "Aseprite 中設定的播放區段"),
    ("Current frame in Aseprite, behaves the same as non-animated mode", "顯示 Aseprite 的目前影格，行為與非動畫模式相同"),
    ("Tag Action", "標籤動作"),
    ("Current non-sprite action of this object", "此物件目前使用的非精靈圖動作"),
    ("Animation frame, uses the same numbering as timeline in Aseprite", "動畫影格，編號與 Aseprite 時間軸相同"),
    # Properties
    ("Full text of the last sync error", "上一次同步錯誤的完整內容"),
    ("Unique but not permanent id for the current file. Prevents accidentally syncing textures from another file",
     "目前檔案工作階段的唯一識別碼，用來避免誤同步其他檔案的貼圖；此識別碼不會永久固定"),
    ("For locking timeline preview range", "用來鎖定時間軸的預覽範圍"),
    ("Lock timeline preview range to action length", "將時間軸預覽範圍鎖定為動作長度"),
    ("Change when UV map updates in Aseprite", "決定何時更新 Aseprite 中顯示的 UV 線稿"),
    ("Update displayed UVs when enabled in the currently open document in Aseprite",
     "目前 Aseprite 文件啟用顯示 UV 時，自動更新 UV 線稿"),
    ("Only update UVs when the document open in Aseprite is also shown in Blender's Image Editor",
     "僅當 Blender 影像編輯器也顯示目前 Aseprite 文件對應的影像時，才更新 UV 線稿"),
    ("Do not sync UV when they change in Blender. UVs can be sent to Aseprite from the image editor menu",
     "Blender 的 UV 改變時不自動同步；可從影像編輯器的精靈圖選單手動傳送"),
    ("Make UVMap size proportional to the size of the image", "讓 UV 線稿的解析度依精靈圖尺寸等比例計算"),
    ("Resolution of the UV layer relative to that of the sprite", "UV 參考圖層解析度相對於精靈圖解析度的倍率"),
    ("Resolution of the UV layer in pixels", "UV 參考圖層的解析度，單位為像素"),
    ("Default color to draw the UVs with", "繪製 UV 線稿時使用的預設顏色與透明度"),
    ("UV line thickness before the scale is applied. For example, with scale 2 and thickness 3, lines are "
     "about 1.5 pixels thick in Aseprite",
     "套用解析度倍率前的 UV 線條粗細。例如倍率為 2、粗細為 3 時，Aseprite 中的線條約為 1.5 像素粗"),
    ("Create and update sprite sheets and sprite actions for the Armory engine (in the material tab) "
     "alongside Pribambase animations",
     "除了 Pribambase 動畫，也為 Armory 引擎建立與更新精靈圖集及動作資料（顯示於材質分頁）"),
    ("Image used for UV animation. The image stores the data. Can be None", "用於 UV 動畫的影像，同時保存動畫資料；可以不指定"),
    ("Shortcut for changing the action to current animation tags", "快速切換為目前精靈圖動畫標籤所對應的動作"),
    ("The file from which the image was created, and that will be synced with this image",
     "此影像所對應的來源檔案，同步時會與該檔案連動"),
    ("Absolute and normalized source path", "轉為絕對路徑並標準化後的來源位置"),
    ("Spritesheet that stores animation frames", "儲存各動畫影格的精靈圖集"),
    ("Index of the image in the spritesheet. Starts at 0", "影像在精靈圖集中的索引，從 0 開始"),
    ("Sync related flags passed to Aseprite with texture list", "隨貼圖清單一併傳給 Aseprite 的同步選項"),
    ("Send all frames via spritesheet", "以精靈圖集傳送全部影格"),
    ("Sync UV changes to sprite", "將 UV 的變更同步到精靈圖"),
    ("Separate sprite layers", "將精靈圖各圖層分開同步"),
    ("Used internally to save the image after the first update from Aseprite, to avoid issues caused by "
     "resetting to an empty image",
     "內部使用：從 Aseprite 首次更新後儲存影像，避免影像重設為空白而造成問題"),
    ("Flag if the image is a layer", "標示此影像是否為分開同步的圖層"),
    ("Flag if the image is a spritesheet", "標示此影像是否為精靈圖集"),
    ("Number of frames in Aseprite's timeline. Can be higher than the number of frames in the spritesheet "
     "due to repeats",
     "Aseprite 時間軸的影格數；重複影格會共用圖集內容，因此可能大於圖集中的格數"),
    ("Spritesheet size in frames", "精靈圖集的欄數與列數，單位為影格格數"),
    ("First frame number", "第一個影格的編號"),
    ("Dimensions of the sprite in pixels. Individual images can be different from that",
     "精靈圖畫布尺寸，單位為像素；個別圖層影像的尺寸可能不同"),
    ("Image for the sprite the action came from", "此動作所對應的來源精靈圖影像"),
    ("Corresponding tag on Aseprite timeline", "Aseprite 時間軸中對應的標籤"),
    # Preferences
    ("Path to Aseprite program. It will be launched by some Pribambase operators. If not specified, the "
     "auto-detected path is used",
     "Aseprite 程式的位置，部分功能會用它啟動 Aseprite；留空時使用自動偵測的位置"),
    ("Port used by the WebSocket server. The Aseprite extension must use the same value to connect",
     "WebSocket 連線使用的連接埠；必須與 Aseprite 擴充套件的設定相同"),
    ("Only accept connections from localhost (127.0.0.1)", "只接受此電腦的連線（127.0.0.1）"),
    ("Minimum time in seconds between two UV map updates. Texture images use a separate update queue",
     "兩次 UV 線稿更新之間的最短秒數；貼圖影像使用另一個更新佇列"),
    ("Name of the reference layer that will be created to display the UVs in Aseprite", "在 Aseprite 中建立的 UV 參考圖層名稱"),
    ("Automatically update UV map in Aseprite, when enabled in the sprite", "精靈圖已啟用顯示 UV 時，自動更新 Aseprite 中的 UV 線稿"),
    ("Changes how the file paths are stored. The add-on follows Blender's setting in Preferences > Save & Load",
     "檔案路徑是否相對於 .blend 儲存；沿用 Blender 的偏好設定 > 儲存與載入設定"),
    ("When sprite timings do not match the scene framerate, move keyframes to the nearest whole frame. "
     "Otherwise, use fractional frames to preserve timing",
     "當精靈圖播放時間與場景影格率無法整除時，將關鍵影格移到最近的整數影格；關閉時保留小數影格以維持原始時間"),
    ("Turn on fake user for add-on-created data (images, actions...) to protect it from disappearing after "
     "file reload. Only affects data created afterwards",
     "替新建立的影像、動作等資料啟用假使用者，避免未被使用的資料在重開檔案後消失；只影響之後建立的資料"),
    ("Save or pack the image and reload it after every sync. A workaround for an image update bug in "
     "Blender 3.1; not recommended because of heavy disk load",
     "每次同步後儲存或打包影像並重新載入。這是舊版 Blender 3.1 影像更新問題的替代方案，可能造成大量磁碟存取，通常不建議開啟"),
    ("An auto-detected standard installation of Aseprite, if any. Without a custom path, this is the one "
     "Pribambase launches",
     "自動偵測到的 Aseprite 程式位置；未指定自訂位置時，Pribambase 會啟動這個程式"),
    ("Name can not be empty", "名稱不可為空白"),
    ("Report the message", "顯示外掛訊息"),
)


def _table():
    labels, messages, conflicts = {}, {}, []
    for group, entries in ((labels, LABELS + DATA_NAMES), (messages, MESSAGES)):
        for english, chinese in entries:
            for other in (labels, messages):
                if other.get(english, chinese) != chinese:
                    conflicts.append(english)
            group[english] = chinese
    return labels, messages, conflicts


_LABELS, _MESSAGES, CONFLICTS = _table()


def translations():
    """The dictionary passed to bpy.app.translations.register()."""
    table = {}
    for english, chinese in _LABELS.items():
        table[(CONTEXT, english)] = chinese
    for english, chinese in _MESSAGES.items():
        table[(CONTEXT, english)] = chinese
        table[(None, english)] = chinese
    return {locale: dict(table) for locale in LOCALES}


def register():
    bpy.app.translations.register(__package__, translations())


def unregister():
    bpy.app.translations.unregister(__package__)
