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


-- interface text in English and Traditional Chinese, see I18n.lua
local tr = pribambase_i18n and pribambase_i18n.tr or function(s) return s end

if app.apiVersion < 41 then
    app.alert{title=tr("Pribambase: Error"), text={tr("This version of Aseprite is not supported"), "",
        tr("Current version:"), tr("  Aseprite: %s"):format(tostring(app.version)), tr("  API: %s"):format(tostring(app.apiVersion)),
        "", tr("Required:"), tr("  Aseprite: 1.3.18.6 or newer"), tr("  API: 41 or newer"),
    }}
    error()

elseif WebSocket == nil then
    app.alert{title=tr("Pribambase: Error"), text={tr("WebSocket functionality is disabled in this Aseprite."),
        tr("If you compile it yourself, add -DENABLE_WEBSOCKET=ON to the CMake options.")}}
    error()

elseif pribambase_dlg then
    -- when everything's already running, only need to pop up the dialog again
    pribambase_dlg:show{ wait = false }

else
    -- start a websocket and change observers

    --[[ global ]] pribambase_docs = pribambase_docs or {} -- used as shadow table for docList, not directly

    local BIT_SYNC_SHEET = 1
    local BIT_SYNC_SHOWUV = 1 << 1
    local BIT_SYNC_LAYERS = 1 << 2
    -- Lua API enum values are not the .ase file / wire identifiers.
    local blend_ids = {}
    for id,name in ipairs({'NORMAL','MULTIPLY','SCREEN','OVERLAY','DARKEN','LIGHTEN',
        'COLOR_DODGE','COLOR_BURN','HARD_LIGHT','SOFT_LIGHT','DIFFERENCE','EXCLUSION',
        'HSL_HUE','HSL_SATURATION','HSL_COLOR','HSL_LUMINOSITY','ADDITION','SUBTRACT','DIVIDE'}) do
        blend_ids[BlendMode[name]]=id-1
    end

    local settings = pribambase_settings
    local ws
    local connected = false
    local peer_version = 0
    local frame_cache = {}
    local pending_sync = false
    -- UV packets are replaceable snapshots. Apply them later, outside the
    -- socket callback, without taking a write lock during selection edits.
    local pending_uv = nil
    local uv_retry_ticks = 0
    local uv_wait_reason = nil
    local syncTimer = nil
    local last_error = nil
    local closing = false
    -- blender file identifier, unique but not permanent (path or random hex string)
    local blendfile = ""
    -- the list of texures open in blender, structured as { identifier:str=flags:int_bitfield }
    local syncList = {}
    -- the list of currently open sprites ever synced, items structured as { blend:str(uid or file), animated:bool, showUV:bool, layers:bool }
    -- needed to a) avoid syncing same named texture to different docs b) (TODO) when blender is not available, store critical changes to process later
    local docList = {}
    -- map MessageID to handler callback
    local handlers = {}
    -- main dialog, created later
    local dlg = nil
    local displayed_status = nil
    -- used to track the change of active sprite
    local spr = app.activeSprite
    -- used to track the change of layer visibility
    local visible = {}
    local visibleCheck = nil
    -- used to track saving the image under a different name
    local sprfile = spr and spr.filename
    -- used to track frame changes
    local frame = -1
    local playback_tag = ""
    -- used to pause the app from processing updates
    local pause_app_change = false
    local pause_spr_change = false
    local pause_dlg_close = false

    local function clearPendingUV()
        pending_uv = nil
        uv_retry_ticks = 0
        uv_wait_reason = nil
    end


    -- Set up an image buffer for two reasons:
    -- a) the active cel might not be the same size as the sprite
    -- b) the sprite might not be in RGBA mode, and it's easier to use ase
    --    than do conversions on the other side.
    local buf = Image(1, 1, ColorMode.RGB)


    local function _eq(a, b)
        return a == b
    end

    -- works around aseprite api raising an error when trying to reference a deleted internal object
    -- note: always false for deleted docobjs. even if they were created from the same one - at this point that information is lost
    local function docobjEquals(a, b)
        -- if internal docobj is deleted, _eq raises an error
        local ok, eq = pcall(_eq, a, b)
        return ok and eq
    end
    
    -- wrap the doc list to turn it into { Sprite => data }  map
    -- ase api creates a new userdata every time it returns a sprite, let's switch to `spr1 == spr2` which uses an internal id check
    setmetatable(docList, {
        __pairs= function(_) return pairs(pribambase_docs) end,
        __newindex= function(_, key, val)
            for k,_ in pairs(pribambase_docs) do
                if docobjEquals(k, key) then
                    pribambase_docs[k] = val
                    return
                end
            end
            pribambase_docs[key] = val
        end,
        __index= function(_, key)
            for k,v in pairs(pribambase_docs) do
                if docobjEquals(k, key) then
                    return v
                end
            end
            return nil
        end })

        
    local function _docListClean(doc)
        local found = false
        for _,s in ipairs(app.sprites) do
            if s == doc then
                found = true
                break
            end
        end
        if not found then
            docList[doc] = nil
        end
    end

    local function docListClean()
        for doc,_ in pairs(pribambase_docs) do
            local found = false
            for _,open in ipairs(app.sprites) do
                if docobjEquals(doc, open) then found = true break end
            end
            if not found then pribambase_docs[doc] = nil end
        end
    end

    local function isUntitled(blend)
        -- hex string means the file is not yet saved
        return not not string.match(blend, "^%x+$")
    end

    -- true for saved sprites, false for unsaved
    local function isSprite(sprName)
        return app.fs.filePath(sprName) and app.fs.isFile(sprName)
    end

    local function findOpenDoc(name, origin)
        for _,s in ipairs(app.sprites) do
            if s.filename == name and (origin == nil or (docList[s] and docList[s].blend == origin)) then
                return s
            end
        end
        return nil
    end

    local function _repl_next(s)
        return string.format("%03d", tonumber(s) + 1)
    end
    local function unique_name(name)
        if syncList[name] ~= nil and not string.match(name, "%d%d%d$") then
            name = name .. "001"
        end

        while syncList[name] ~= nil do
            name = string.gsub(name, "%d%d%d$", _repl_next)
        end
        return name
    end

    local function _co_ilayers(layers, i, includeGroups)
        for _,layer in ipairs(layers) do
            if layer.isGroup then
                if includeGroups then
                    coroutine.yield(i, layer)
                    i = i + 1
                end
                i = _co_ilayers(layer.layers, i, includeGroups)
            elseif not layer.isReference then
                coroutine.yield(i, layer)
                i = i + 1
            end
        end
        return i
    end
    
    -- iterate over all image layers
    local function ilayers(group, includeGroups)
        local co = coroutine.create(function () _co_ilayers(group.layers, 1, includeGroups) end)
        return function ()
          local _ok, i, layer = coroutine.resume(co)
          return i, layer
        end
    end

    --[[
        State-independent messsage packing functions.
        May have multiple returns, WebSocket:send() concatenates its arguments
    ]]

    local function messageActiveSprite(opts)
        local id = string.byte('A')
        local name = opts.name
        return string.pack("<Bs4", id, name)
    end

    local function messageImage(opts)
        local sprite = opts.sprite
        local name = opts.name or ""
        local flags = opts.flags
        local id = string.byte('I')

        if buf.width ~= sprite.width or buf.height ~= sprite.height then
            buf:resize(sprite.width, sprite.height)
        end

        buf:clear()
        buf:drawSprite(sprite, opts.frame)

        return string.pack("<BHHHHs4I4", id, buf.width, buf.height, opts.frame.frameNumber - 1, flags, name, buf.rowStride * buf.height), buf.bytes
    end

    local _frames, _infos = {}, {}
    local function paletteKey(sprite)
        if sprite.colorMode ~= ColorMode.INDEXED then return "" end
        local values = {}
        for pi=1,#sprite.palettes do
            local palette=sprite.palettes[pi]
            for i=0,#palette-1 do values[#values+1] = tostring(palette:getColor(i).rgbaPixel) end
        end
        return table.concat(values, ',') .. ':' .. tostring(sprite.transparentColor)
    end

    local function frameKey(sprite, frame, palette)
        local values = {sprite.width, sprite.height, sprite.colorMode, palette}
        for _,layer in ilayers(sprite,true) do
            values[#values+1] = tostring(layer.id) .. ':' .. tostring(layer.isVisible) .. ':' .. tostring(layer.opacity or 255) .. ':' .. tostring(layer.blendMode)
            if not layer.isGroup then
                local cel = layer:cel(frame)
                if cel then
                    values[#values+1] = table.concat({cel.image.id,cel.image.version,cel.position.x,cel.position.y,cel.opacity}, ':')
                end
            end
        end
        return table.concat(values,'|')
    end

    local function messageSpritesheet(opts)
        local sprite, name = opts.sprite, opts.name or ""
        local nframes = #sprite.frames
        local size = sprite.width * sprite.height * 4
        if size * nframes > 256 * 1024 * 1024 then error(tr('Animation data exceeds 256 MiB. Use a smaller size or fewer frames')) end
        if buf.width ~= sprite.width or buf.height ~= sprite.height then buf:resize(sprite.width,sprite.height) end
        local old = frame_cache[name]
        local full = not old or old.width ~= sprite.width or old.height ~= sprite.height or #old.keys ~= nframes
        -- A tile's pixels can change without changing the cel's tile-index image.
        -- Recompose tilemap animations until the API exposes a complete tile revision.
        for _,layer in ilayers(sprite) do
            if layer.isTilemap then full=true break end
        end
        local cache = {width=sprite.width,height=sprite.height,keys={}}
        local patches, infos = {}, {}
        local changed = 0
        local palette = paletteKey(sprite)
        for i,frame in ipairs(sprite.frames) do
            local key = frameKey(sprite,frame,palette)
            cache.keys[i] = key
            infos[#infos+1] = string.pack('<I4I4',i-1,math.max(1,math.floor(1000*frame.duration+0.5)))
            if full or old.keys[i] ~= key then
                buf:clear()
                buf:drawSprite(sprite,frame)
                patches[#patches+1] = string.pack('<I4s4',i-1,buf.bytes)
                changed = changed + 1
            end
        end
        infos[#infos+1] = string.pack('<I4s4',#sprite.tags,opts.tag)
        for _,tag in ipairs(sprite.tags) do
            infos[#infos+1] = string.pack('<s4I4I4I4B',tag.name,tag.fromFrame.frameNumber-1,tag.toFrame.frameNumber-1,tag.repeats or 0,tag.aniDir)
        end
        frame_cache[name] = cache
        local start = app.preferences.document(sprite).timeline.first_frame
        return string.pack('<BHHs4i4I4I4',string.byte('g'),sprite.width,sprite.height,name,start,nframes,opts.frame.frameNumber-1),
            table.concat(infos),string.pack('<BI4',full and 1 or 0,changed),table.concat(patches)
    end

    local function messageFrame(opts)
        local sprite = opts.sprite
        local start = app.preferences.document(sprite).timeline.first_frame -- NOTE same as spritesheet

        for i=1,opts.last - opts.first + 1 do
            local frame = opts.first + i
            _infos[i] = string.pack("<I4I4", frame - 1, math.max(1, math.floor(1000 * sprite.frames[frame].duration + 0.5)))
        end

        for i=opts.last - opts.first + 2,#_infos do
            _infos[i] = nil
        end

        return string.pack("<BI4s4i4I4", string.byte('F'), opts.frame, sprite.filename, start, #_infos), table.unpack(_infos)
    end

    local function rgbaBytes(sprite, cel)
        if sprite.colorMode == ColorMode.RGB then return cel.image.bytes end
        local data, result = cel.image.bytes, {}
        if sprite.colorMode == ColorMode.GRAY then
            for i=1,#data,2 do
                local value,alpha = string.byte(data,i,i+1)
                result[#result+1] = string.char(value,value,value,alpha)
            end
        else
            local palette = sprite.palettes[1]
            for pi=1,#sprite.palettes do
                local candidate=sprite.palettes[pi]
                if candidate.frame.frameNumber <= cel.frame.frameNumber then palette=candidate end
            end
            local colors = {}
            for i=0,#palette-1 do
                local c=palette:getColor(i)
                local transparent = not cel.layer.isBackground and i == sprite.transparentColor
                colors[i] = string.char(c.red,c.green,c.blue,transparent and 0 or c.alpha)
            end
            for i=1,#data do result[#result+1] = colors[string.byte(data,i)] or string.char(0,0,0,0) end
        end
        return table.concat(result)
    end

    local function messageImageLayers(opts)
        local sprite,frame,name = opts.sprite,opts.frame,opts.name or ""
        local groups, group_ids, data = {}, {}, {}
        for _,layer in ipairs(sprite.layers) do
            if layer.isGroup then
                groups[#groups+1] = string.pack('<s4',layer.name)
                group_ids[layer.id] = #groups
            end
        end
        local count = 0
        for _,layer in ilayers(sprite) do
            if layer.isTilemap then error(tr('Layer sync only supports pixel layers. For sprites with tilemaps, turn off Layers and sync the flattened image')) end
            local opacity = layer.isVisible and layer.opacity or 0
            local group = 0
            local parent = layer.parent
            while not docobjEquals(parent,sprite) do
                if not parent.isVisible then opacity=0 end
                opacity=math.floor(opacity*(parent.opacity or 255)/255+0.5)
                if group_ids[parent.id] then group=group_ids[parent.id] end
                parent=parent.parent
            end
            local cel=layer:cel(frame)
            local x,y,w,h,pixels=0,0,0,0,''
            if cel then
                local bounds=cel.bounds
                x,y,w,h=bounds.x,bounds.y,bounds.width,bounds.height
                pixels=rgbaBytes(sprite,cel)
                opacity=math.floor(opacity*cel.opacity/255+0.5)
            end
            local blend=blend_ids[layer.blendMode]
            if blend==nil then error(tr('This Aseprite layer blend mode is not supported')) end
            data[#data+1]=string.pack('<I4HHHhhHHs4s4',layer.id,blend,opacity,group,x,y,w,h,layer.name,pixels)
            count=count+1
        end
        return string.pack('<BHHs4HI4I4',string.byte('L'),sprite.width,sprite.height,name,opts.flags,#groups,count),table.concat(groups),table.concat(data)
    end

    local function messageChangeName(opts)
        return string.pack("<Bs4s4", string.byte('C'), opts.from, opts.to)
    end

    local function messageNewTexture(opts)
        return string.pack("<Bs4s4H", string.byte('O'), opts.name, opts.path, opts.flags)
    end

    local function _messageBatchImpl(msg, ...)
        -- FIXME this is not lisp
        if msg then
            return string.pack("<I4", #msg), msg, _messageBatchImpl(...)
        end
    end

    local function messageBatch(count, ...)
        return string.pack("<BH", string.byte('['), count), _messageBatchImpl(...)
    end


    --[[ Messaging logic ]]

    local function sendImage(name)
        if connected and peer_version == 27 and spr ~= nil then
            local flags = syncList[name] or 0
            ws:sendBinary(messageImage{ sprite=spr, name=name, frame=app.activeFrame, flags=flags})
        end
    end

    local function sendImageLayers(name)
        if connected and peer_version == 27 and spr ~= nil then
            local flags = syncList[name] or 0
            ws:sendBinary(messageImageLayers{ sprite=spr, name=name, frame=app.activeFrame, flags=flags })
        end
    end

    local function sendSpritesheet(name)
        if connected and peer_version == 27 and spr ~= nil then
            local tag = ""
            if app.activeTag ~= nil and not app.preferences.editor.play_all then
                tag = app.activeTag.name
            end
            ws:sendBinary(messageSpritesheet{ sprite=spr, name=name, frame=app.activeFrame, tag=tag })
        end
    end

    local function sendActiveSprite(name)
        if connected and peer_version == 27 then
            ws:sendBinary(messageActiveSprite{ name=name })
        end
    end

    local function sendNewTexture()
        if spr == nil then
            return
        end

        local popup = Dialog{ title=tr("Add to Blender: Texture Name and Sync Mode") }
        local file = isSprite(spr.filename)

        if file then
            popup:label{ text=spr.filename }
        else
            popup:entry{ id="name", text=unique_name(spr.filename or "Sprite"), focus=true }
        end
        popup:check{ id="animated", text=tr("Animation"), onclick=function() popup:modify{ id="layers", visible = not popup.data.animated } end}
        popup:newrow()
        popup:check{ id="layers", text=tr("Layers"), visible=true, onclick=function() popup:modify{ id="animated", visible = not popup.data.layers } end}
        popup:button{ id="cancel", text=tr("Cancel")}
        popup:button{ id="ok", text=tr("OK"), focus=true}
        popup:show()

        if popup.data.ok then
            docList[spr] = { blend=blendfile, animated=popup.data.animated, showUV=false, layers=popup.data.layers }
            local flags = (popup.data.animated and BIT_SYNC_SHEET or 0) | (popup.data.layers and BIT_SYNC_LAYERS or 0)

            if file then
                ws:sendBinary(messageNewTexture{ name="", path=spr.filename, flags=flags })
            else
                spr.filename = unique_name(popup.data.name)
                app.command.RunScript() -- refresh name on the tab
                ws:sendBinary(messageNewTexture{ name=spr.filename, path="", flags=flags })
            end
        end
    end


    -- creates a reference layer that is scaled to fill the sprite
    -- it generates several undos - consider wrapping with `app.transaction`
    local function show_uv(w, h, opacity, name, data)
        assert(w>0 and h>0 and #data==w*h*4, tr('Invalid pixel data for the UV reference layer'))
        local marker='Pribambase UV overlay v27'
        local refLayer
        for _,layer in ipairs(spr.layers) do
            if layer.isReference and layer.data==marker then refLayer=layer break end
        end
        if not refLayer then
            local active=app.activeLayer
            app.command.NewLayer{reference=true}
            refLayer=app.activeLayer
            refLayer.name=name
            refLayer.data=marker
            refLayer.opacity=opacity
            refLayer.stackIndex=#spr.layers
            app.activeLayer=active
        end
        local overlay=Image(w,h,spr.colorMode)
        if spr.colorMode==ColorMode.RGB then
            overlay.bytes=data
        else
            overlay:clear(spr.colorMode==ColorMode.INDEXED and spr.transparentColor or 0)
            local palette=spr.palettes[1]
            local mapped={}
            for i=0,w*h-1 do
                local r,g,b,a=string.byte(data,i*4+1,i*4+4)
                local pixel
                if spr.colorMode==ColorMode.GRAY then
                    pixel=app.pixelColor.graya(math.floor((r*299+g*587+b*114)/1000+0.5),a)
                elseif a>64 then
                    local key=r*65536+g*256+b
                    pixel=mapped[key]
                    if not pixel then
                        local best=math.huge
                        for n=0,#palette-1 do
                            local color=palette:getColor(n)
                            local distance=(color.red-r)^2+(color.green-g)^2+(color.blue-b)^2
                            if n~=spr.transparentColor and distance<best then best=distance pixel=n end
                        end
                        pixel=pixel or spr.transparentColor
                        mapped[key]=pixel
                    end
                end
                if pixel then overlay:drawPixel(i%w,i//w,pixel) end
            end
        end
        overlay:resize(spr.width,spr.height)
        local cel=refLayer:cel(1)
        if cel then cel.image=overlay else cel=spr:newCel(refLayer,1,overlay) end
        cel.position=Point(0,0)
        app.refresh()
    end

    -- check if the file got renamed
    local function checkFilename()
        if spr == nil or not connected or peer_version ~= 27 then return end

        local newname = spr.filename
        if spr and spr == app.activeSprite and syncList[sprfile] ~= nil and docList[spr] and docList[spr].blend == blendfile and newname ~= sprfile then
            -- renamed
            if sprfile ~= "" then
                ws:sendBinary(messageChangeName{ from=sprfile, to=newname })
            end

            syncList[newname] = syncList[sprfile]
            syncList[sprfile] = nil

            sprfile = newname
        elseif spr then
            sprfile = newname
        end
    end

    
    -- in versions since 16, name change can be handled immediately via an event
    -- in older version, it can only be checked at some other time (e.g. image update)
    local function watchFilename(s)
        if app.apiVersion >= 16 and s then
            s.events:off(checkFilename)
            s.events:on("filenamechange", checkFilename)
        end
    end

    local function unwatchFilename(s)
        if app.apiVersion >= 16 and s then
            s.events:off(checkFilename)
        end
    end


    local function flushSprite()
        if spr == nil or pause_spr_change then return end

        checkFilename()

        local s = spr.filename
        if syncList[s] ~= nil and docList[spr] and docList[spr].blend == blendfile then
            if docList[spr].animated then
                sendSpritesheet(s)
            elseif docList[spr].layers then
                sendImageLayers(s)
            else
                sendImage(s)
            end
            return true
        end
        return false
    end


    local function syncSprite()
        if not pause_spr_change then pending_sync=true end
    end

    local function watchSprite(sprite)
        if not sprite then return end
        sprite.events:off(syncSprite)
        for _,event in ipairs({'change','layerblendmode','layername','layeropacity','layervisibility'}) do
            sprite.events:on(event,syncSprite)
        end
        watchFilename(sprite)
    end

    local function unwatchSprite(sprite)
        if not sprite then return end
        pcall(function() sprite.events:off(syncSprite) unwatchFilename(sprite) end)
    end

    local updateDialog = nil -- function(status:string|nil)
    
    
    local function onVisibleCheck()
        if app.activeSprite == nil then
            return
        end
        
        local changed = false
        local n = 0
        
        -- catches added/deleted layers, no moved. occasional extra updates is too infrequent to jam
        for i,layer in ilayers(app.activeSprite, true) do
            n = i
            
            if (visible[i] == nil and app.activeSprite == spr) then
                -- mismatched length is a sign that a layer was added (as long as it's same sprite)
                -- and the update is already handled by sprite change
                -- do not break here, bc we're updating the cached state in this loop too
                changed = false
                
            elseif visible[i] ~= layer.isVisible then
                changed = true
            end
            
            visible[i] = layer.isVisible
        end
        
        -- extra elements are a sign that layers were removed
        local m = #visible
        if m > n then
            changed = false
            for _=n+1,m do
                table.remove(visible)
            end
        end
        
        if changed then
            syncSprite()
        end
    end


    local function onAppChange()
        if pause_app_change then return end
        local tag = app.activeTag and app.activeTag.name or ''
        if tag ~= playback_tag then
            playback_tag=tag
            syncSprite()
        end
        checkFilename()

        if app.activeSprite ~= spr then
            unwatchSprite(spr)
            docListClean()
            spr=app.activeSprite
            sprfile=spr and spr.filename or ''
            frame=app.activeFrame and app.activeFrame.frameNumber or -1
            if spr then
                local sf=spr.filename
                if syncList[sf] ~= nil and (docList[spr] == nil or docList[spr].blend == blendfile or isSprite(sf)) then
                    docList[spr]={blend=blendfile,animated=(syncList[sf]&BIT_SYNC_SHEET~=0),showUV=(syncList[sf]&BIT_SYNC_SHOWUV~=0),layers=(syncList[sf]&BIT_SYNC_LAYERS~=0)}
                end
                watchSprite(spr)
                syncSprite()
                sendActiveSprite(sf)
            else
                sendActiveSprite('')
            end
            updateDialog()
        elseif spr and connected and peer_version == 27 and app.activeFrame.frameNumber ~= frame then
            frame = app.activeFrame.frameNumber
            if docList[spr] and docList[spr].animated then
                -- all the data is already there, so we can avoid sending it each frame for a lot better performance
                local first, last = 0, #spr.frames - 1
                if app.activeTag ~= nil and not app.preferences.editor.play_all then
                    first, last = app.activeTag.fromFrame.frameNumber - 1, app.activeTag.toFrame.frameNumber - 1
                end
                -- ignore some weird behavior for activeTag/Frame persisting after frames get deleted
                if math.max(frame, first, last) <= #spr.frames then
                    ws:sendBinary(messageFrame{ sprite=spr, frame=frame, first=first, last=last })
                end
            else
                syncSprite()
            end
        end
    end


    -- stop change handlers while executing code, appChange is called in the end unless supressed
    local function batchAppChanges(fn,supress)
        local previous=pause_app_change
        pause_app_change=true
        local ok,err=xpcall(fn,debug.traceback)
        pause_app_change=previous
        if not ok then error(err) end
        if not supress then onAppChange() end
    end

    -- clean up
    local function cleanup()
        if closing then return end
        closing=true
        pause_dlg_close=true
        if dlg and settings.window_persistent then
            settings.window_x=dlg.bounds.x
            settings.window_y=dlg.bounds.y
        end
        if ws ~= nil then ws:close() end
        if dlg ~= nil then
            local d = dlg -- avoid calling ui onClose callback
            dlg = nil
            d:close()
        end
        pribambase_dlg = nil
        pribambase_cleanup = nil
        unwatchSprite(spr)
        if syncTimer then syncTimer:stop() syncTimer=nil end
        frame_cache={}
        pending_sync=false
        clearPendingUV()
        if visibleCheck ~= nil then
            visibleCheck:stop()
            visibleCheck = nil
        end
        app.events:off(onAppChange)
    end


    pribambase_cleanup = cleanup

    --[[ Message handlers  ]]

    local function handleImage(msg)
        local _id, w, h, name, pixels = string.unpack("<BHHs4s4", msg)
        assert(w>0 and h>0 and #pixels==w*h*4, tr('Invalid image pixel data from Blender'))
        local origin = not isSprite(name) and blendfile or nil
        local sprite = findOpenDoc(name, origin)
        local function link_document(doc)
            local flags=syncList[name]
            if #name>0 and flags~=nil then
                docList[doc]={blend=blendfile,animated=(flags & BIT_SYNC_SHEET~=0),showUV=(flags & BIT_SYNC_SHOWUV~=0),layers=(flags & BIT_SYNC_LAYERS~=0)}
            end
        end

        if sprite ~= nil and name ~= "" then
            -- not updating existing images for time being, bc the result is only obvious for 1-layer 1-frame sprites
            link_document(sprite)
            app.activeSprite = sprite
        else
            batchAppChanges(function()
                    sprite = Sprite(w, h, ColorMode.RGB)
                    if #name > 0 then
                        sprite.filename = name
                    end
                    app.command.LoadPalette{ preset="default" } -- also functions as a hack to reload tab name and window title
                    -- first cel is created with the sprite
                    ---@diagnostic disable-next-line: need-check-nil
                    sprite.cels[1].image.bytes = pixels
                    link_document(sprite)
                end)
        end

        syncSprite()
    end


    local function handleUVMap(msg)
        local _id, opacity, w, h, target, layer, pixels = string.unpack("<BBHHs4s4s4", msg)
        assert(w>0 and h>0 and #pixels==w*h*4, tr('Invalid pixel data for the UV reference layer'))

        if spr == nil or spr.filename ~= target then
            return
        end

        -- Keep the latest update for this exact document/file session. New
        -- packets must not reset the backoff after a lock failure.
        if not pending_uv or not docobjEquals(pending_uv.sprite, spr) or pending_uv.blend ~= blendfile then
            clearPendingUV()
        end
        pending_uv = {sprite=spr, blend=blendfile, target=target,
            width=w, height=h, opacity=opacity, layer=layer, pixels=pixels}
    end


    local function flushPendingUV()
        local update = pending_uv
        if not update then return end
        local current = app.activeSprite
        if not connected or peer_version ~= 27 or not current or
            update.blend ~= blendfile or not docobjEquals(current, update.sprite) or
            not docobjEquals(spr, update.sprite) or current.filename ~= update.target then
            clearPendingUV()
            return 'DROPPED'
        end

        -- The API does not expose floating-transform ownership. A nonempty
        -- selection is the conservative signal: leave the user's transform,
        -- layer, tool and selection untouched until they clear the selection.
        if not current.selection.isEmpty then
            uv_wait_reason = tr('UV paused: selection active, updates after deselecting')
            return 'WAITING'
        end
        if uv_retry_ticks > 0 then
            uv_retry_ticks = uv_retry_ticks - 1
            return 'WAITING'
        end

        local entered = false
        local previous=pause_spr_change
        pause_spr_change=true
        local ok,err=xpcall(function()
            app.transaction(tr('Update UV Reference Layer'),function()
                entered = true
                show_uv(update.width,update.height,update.opacity,update.layer,update.pixels)
            end)
        end,debug.traceback)
        pause_spr_change=previous
        if not ok then
            -- Only a failure to enter the transaction is retryable. Never
            -- suppress a real error raised by the UV-writing callback.
            if not entered and tostring(err):find('cannot lock document for transaction',1,true) then
                uv_retry_ticks = 6 -- about 350 ms between attempts on the 50 ms timer
                uv_wait_reason = tr('UV paused: document busy, will retry')
                return 'WAITING'
            end
            clearPendingUV()
            return 'ERROR', err
        end
        if pending_uv == update then clearPendingUV() end
        return 'APPLIED'
    end


    local function handleTextureList(msg)
        local ml = #msg
        local synced = spr and syncList[spr.filename]
        local bflen = string.unpack("<I4", msg, 2)
        local offset = 2 + 4 + bflen -- start of the image names

        local previous_blend=blendfile
        blendfile = string.unpack("<s4", msg, 2)
        if previous_blend ~= blendfile then
            frame_cache={}
            synced=false
            clearPendingUV()
        end
        updateDialog(tr("Connected to Blender"))

        syncList = {}

        while offset < ml do
            local len = string.unpack("<I4", msg, offset)
            local name, flags = string.unpack("<s4I2", msg, offset)
            syncList[name] = flags
            offset = offset + 6 + len -- 6 is string:packsize("<s4I2")
        end

        for _,s in ipairs(app.sprites) do
            local sf = s.filename
            if syncList[sf] ~= nil and (docList[s] == nil or docList[s].blend == blendfile or isSprite(sf)) then
                docList[s] = { blend=blendfile, 
                    animated=(syncList[sf] & BIT_SYNC_SHEET ~= 0),
                    showUV=(syncList[sf] & BIT_SYNC_SHOWUV ~= 0),
                    layers=(syncList[sf] & BIT_SYNC_LAYERS ~= 0)}
            end
        end

        if spr and docList[spr] and (
                dlg.data.animated ~= docList[spr].animated or
                dlg.data.layers ~= docList[spr].layers or
                dlg.data.showuv ~= docList[spr].showUV) then
            synced = false
        end
        
        updateDialog()

        if not synced then
            syncSprite()
        end
    end


    local function handleNewSprite(msg)
        -- creating sprite triggers the app change handler several times
        -- let's pause it and call later manually
        batchAppChanges(function()
                local _id, mode, w, h, flags, name = string.unpack("<BBHHHs4", msg)

                if mode == 0 then mode = ColorMode.RGB
                elseif mode == 1 then mode = ColorMode.INDEXED
                elseif mode == 2 then mode = ColorMode.GRAY end

                local create = Sprite(w, h, mode)
                create.filename = name
                app.command.LoadPalette{ preset="default" } -- also functions as a hack to reload tab name and window title
                sprfile = name

                syncList[name] = flags
                docList[create] = {
                    blend=blendfile,
                    animated=(flags & BIT_SYNC_SHEET ~= 0),
                    showUV=(flags & BIT_SYNC_SHOWUV ~= 0),
                    layers=(flags & BIT_SYNC_LAYERS ~= 0)}
            end)
    end


    local function handleFocus(msg)
        local _id, path = string.unpack("<Bs4", msg)

        local s = findOpenDoc(path, isSprite(path) and blendfile or nil)
        if s then
            app.activeSprite = s
        end
    end


    local function handleOpenSprite(msg)
        local _id, flags, path = string.unpack("<BHs4", msg)
        local opened = findOpenDoc(path) -- ignore blendfile origin here bc this message is always file-based

        syncList[path] = flags

        if opened then
            docList[opened] = {
                blend=blendfile,
                animated=(flags & BIT_SYNC_SHEET ~= 0),
                showUV=(flags & BIT_SYNC_SHOWUV ~= 0),
                layers=(flags & BIT_SYNC_LAYERS ~= 0)}

            if app.activeSprite ~= opened then
                app.activeSprite = opened
            else
                syncSprite()
            end
        elseif isSprite(path) then -- check if absolute path; message can't contain rel path, so getting one mean it's a datablock name, and we don't need to open it if it isn't
            batchAppChanges(function()
                    s = Sprite{ fromFile=path }
                    syncList[path] = flags
                    docList[s] = { blend=blendfile, 
                        animated=(flags & BIT_SYNC_SHEET ~= 0),
                        showUV=(flags & BIT_SYNC_SHOWUV ~= 0),
                        layers=(flags & BIT_SYNC_LAYERS ~= 0)}
                end)
        end
    end


    local function handleBatch(msg)
        local _id,count = string.unpack("<BH", msg)
        local offset = 4
        for _=1,count do
            -- peek the data length and id inside the batched command
            local len, id = string.unpack("<I4B", msg, offset)
            -- the command as if it arrived alone
            local message = string.unpack("<s4", msg, offset)
            handlers[id](message)
            -- pcall(handlers[id], message) TODO uncomment
            offset = offset + 4 + len
        end
    end


    local function handlePeek(msg)
        local _id, count = string.unpack("<BH", msg)
        local offset = 4
        batchAppChanges(function()
            for i=1,count do
                local len = string.unpack("<I4", msg, offset)
                local name, flags = string.unpack("<s4I2", msg, offset)
                offset = offset + 6 + len -- 6 is string:packsize("<s4I2")

                local animated = flags & BIT_SYNC_SHEET ~= 0
                local layers = flags & BIT_SYNC_LAYERS ~= 0
                local s = Sprite{fromFile=name}
                local flags = syncList[name] or 0
                if animated then
                    local tag = ""
                    if app.activeTag ~= nil and not app.preferences.editor.play_all then
                        tag = app.activeTag.name
                    end
                    ws:sendBinary(messageSpritesheet{ sprite=s, name=name, frame=app.activeFrame, tag=tag })
                elseif layers then
                    ws:sendBinary(messageImageLayers{ sprite=s, name=name, frame=app.activeFrame, flags=flags })
                else
                    ws:sendBinary(messageImage{ sprite=s, name=name, frame=app.activeFrame , flags=flags})
                end
                s:close()
            end
        end, true)
    end


    handlers = {
        [string.byte('V')] = function(msg)
            local _id,version=string.unpack('<BH',msg)
            if version ~= 27 then error(tr('Protocol version mismatch. Update Pribambase Modern in both Blender and Aseprite')) end
            peer_version=version
            frame_cache={}
            sendActiveSprite(spr and spr.filename or '')
        end,
        [string.byte('R')] = function()
            frame_cache={}
            last_error=nil
            syncSprite()
        end,
        [string.byte('I')] = handleImage,
        [string.byte('[')] = handleBatch,
        [string.byte('M')] = handleUVMap,
        [string.byte('L')] = handleTextureList,
        [string.byte('S')] = handleNewSprite,
        [string.byte('O')] = handleOpenSprite,
        [string.byte('F')] = handleFocus,
        [string.byte('P')] = handlePeek,
    }


    --[[ UI callbacks ]]

    -- t is for type, there's already a lua function
    local function receive(t, message)
        if closing then return end
        if t == WebSocketMessageType.BINARY then
            local ok,err=xpcall(function()
                local id=string.unpack('<B',message)
                if not handlers[id] then error(tr('Unsupported message received. Update the extension in both Blender and Aseprite')) end
                handlers[id](message)
            end,debug.traceback)
            if not ok then
                last_error=tostring(err)
                frame_cache={}
                updateDialog(tr('Sync error: %s'):format(last_error))
                print(last_error)
            end

        elseif t == WebSocketMessageType.OPEN then
            connected = true
            peer_version = 0
            frame_cache = {}
            updateDialog(tr("Waiting for Blender to report the protocol version..."))
            -- animated and sendopen are modified during texture list sync

            if spr ~= nil then
                watchSprite(spr)
                sendActiveSprite(spr.filename)
            end


        elseif t == WebSocketMessageType.CLOSE and dlg ~= nil then
            connected=false
            peer_version=0
            frame_cache={}
            clearPendingUV()
            updateDialog(tr("Connection lost, reconnecting..."))
            unwatchSprite(spr)
        end

        checkFilename()
    end


    local function changeAnimated()
        local val = dlg.data.animated
        local sf = spr.filename
        if syncList[sf] ~= nil then
            syncList[sf] = (val and (syncList[sf] | BIT_SYNC_SHEET) or (syncList[sf] & ~BIT_SYNC_SHEET))
        end
        if docList[spr] ~= nil then
            docList[spr].animated = val
        end
        syncSprite()
        updateDialog()
    end


    local function changeLayers()
        local val = dlg.data.layers
        local sf = spr.filename
        if syncList[sf] ~= nil then
            syncList[sf] = (val and (syncList[sf] | BIT_SYNC_LAYERS) or (syncList[sf] & ~BIT_SYNC_LAYERS))
        end
        if docList[spr] ~= nil then
            docList[spr].layers = val
        end
        syncSprite()
        updateDialog()
    end


    local function changeShowUV()
        local val = dlg.data.showuv
        if not val then clearPendingUV() end
        local sf = spr.filename
        if syncList[sf] ~= nil then
            syncList[sf] = (val and (syncList[sf] | BIT_SYNC_SHOWUV) or (syncList[sf] & ~BIT_SYNC_SHOWUV))
        end
        if docList[spr] ~= nil then
            docList[spr].showUV = val
        end
        
        local s = spr.filename
        if syncList[sf] & BIT_SYNC_LAYERS ~= 0 then
            sendImageLayers(s)
        else
            -- sync non-spritesheet image for spritesheets
            if syncList[s] ~= nil and docList[spr] and docList[spr].blend == blendfile then
                sendImage(s)
            end
        end

        updateDialog(not val and tr('UV auto update is off') or nil)
    end


    local function dlgClose()
        if pause_dlg_close or not dlg then
            return
        end
        pause_dlg_close = true
        if pribambase_settings.window_persistent then
            local b = dlg.bounds
            pribambase_settings.window_x = b.x
            pribambase_settings.window_y = b.y
        end
        cleanup()
        pause_dlg_close = false
    end


    local function dlgMove()
        -- restore saved position if needed
        -- only call after showing the dialog for the first time, it makes assumptions about default
        -- positioning
        if pribambase_settings.window_persistent then
            local b = dlg.bounds -- looks like this creates a table each time
            local scrw, scrh = b.x * 2 + b.width, b.y * 2 + b.height

            b.x = pribambase_settings.window_x
            b.y = pribambase_settings.window_y

            -- clamp position so that after resizing window the popup stays inside the client area
            if b.x < 0 then b.x = 0 end
            if b.x > scrw - b.width then b.x = scrw - b.width end
            if b.y < 0 then b.y = 0 end
            if b.y > scrh - b.height then b.y = scrh - b.height end

            dlg.bounds = b -- assigning will move dialog
        end
    end


    -- set up a websocket
    ws = WebSocket{
        url=table.concat{"http://", settings.host, ":", settings.port},
        onreceive=receive,
        deflate=false
    }

    -- doclist can have stuff from the last launch
    docListClean()

    app.events:on("sitechange", onAppChange)
    if app.apiVersion >= 21 then
        visibleCheck = Timer{interval=1.0, ontick=onVisibleCheck }
        visibleCheck:start()
    end
    
    syncTimer=Timer{interval=0.05,ontick=function()
        local uv_state,uv_error=flushPendingUV()
        if uv_state == 'ERROR' then
            last_error=tostring(uv_error)
            updateDialog(tr('UV update failed, see the console for details'))
            print(last_error)
        elseif uv_state == 'WAITING' and uv_wait_reason ~= displayed_status then
            updateDialog()
        elseif not last_error and uv_state == 'APPLIED' then
            updateDialog(tr('UV updated'))
        elseif not last_error and uv_state == 'DROPPED' then
            updateDialog(tr('Connected to Blender'))
        end
        if pending_sync and connected and peer_version == 27 then
            pending_sync=false
            local ok,err=xpcall(flushSprite,debug.traceback)
            if not ok then
                frame_cache={}
                last_error=tostring(err)
                updateDialog(tr('Sync error: %s'):format(last_error))
                print(last_error)
            elseif err and not last_error then
                updateDialog(tr('Synced %s'):format(os.date('%H:%M:%S')))
            elseif not last_error then
                updateDialog(spr and tr('Press "Add to Blendfile" to link this document') or tr('Connected to Blender'))
            end
        end
    end}
    syncTimer:start()

    -- create an UI
    
    dlg = Dialog{ title=tr("Pribambase Sync"), onclose=dlgClose }
    --[[ global ]] pribambase_dlg = dlg


    updateDialog = function(status)
        if not dlg then return end
        local sync = (spr ~= nil and syncList[spr.filename])
        local doc =  (spr ~= nil and docList[spr])

        local layers = (spr ~= nil and doc and doc.layers)
        local animated = (spr ~= nil and doc and doc.animated)

        if connected and pending_uv and uv_wait_reason and not last_error then
            status=uv_wait_reason
        end
        if status and status ~= displayed_status then
            dlg:modify{ id="status", text=status }
            displayed_status=status
        end
        dlg:modify{ id="reconnect", visible=(not connected) }
        dlg:modify{ id="animated", visible=(connected and spr ~= nil and sync ~= nil and not layers), selected=animated }
        dlg:modify{ id="showuv", visible=(connected and spr ~= nil and sync ~= nil), selected=(spr and doc and doc.showUV) }
        dlg:modify{ id="layers", visible=(connected and spr ~= nil and sync ~= nil and not animated), selected=layers }
        dlg:modify{ id="sendopen", visible=(connected and spr ~= nil and sync == nil) }
    end


    dlg:label{ id="status", text=tr("Connecting...") }
    dlg:button{ id="reconnect", text=tr("Reconnect"), onclick=function() ws:close() ws:connect() end }

    dlg:button{text=tr("Full Sync"),onclick=function() frame_cache={} last_error=nil syncSprite() end}

    dlg:check{ id="animated", text=tr("Animation"), onclick=changeAnimated, selected=(spr and docList[spr] and docList[spr].animated) }

    dlg:newrow()
    dlg:check{ id="layers", text=tr("Layers"), onclick=changeLayers, selected=(spr and docList[spr] and docList[spr].layers) }

    dlg:newrow()
    dlg:check{ id="showuv", text=tr("Show UV"), onclick=changeShowUV, selected=(spr and docList[spr] and docList[spr].showUV) }
    dlg:button{ id="sendopen", text=tr("Add to Blendfile"), onclick=sendNewTexture }

    dlg:newrow()
    dlg:button{ text=tr("X Stop"), onclick=dlgClose }
    dlg:button{ text=tr("_ Hide"), onclick=function() pause_dlg_close = true dlg:close() pause_dlg_close = false end }

    updateDialog()

    -- lesgoo
    ws:connect()
    dlg:show{ wait=false }
    dlgMove()
end
