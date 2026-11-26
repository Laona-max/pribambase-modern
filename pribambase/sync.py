# Copyright (c) 2021 lampysprites
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

from __future__ import annotations
from aiohttp.web_ws import WebSocketResponse

import bpy
import asyncio
import aiohttp
from aiohttp import web
from time import time
from itertools import chain

from . import async_loop
from . import util
from .image import uv_lines
from .messaging import encode
from .addon import addon
from .i18n import rpt


class Server:
    def __init__(self, host="localhost", port=34613):
        self.host, self.port = host, port
        self._ws = self._runner = self._site = None
        self.ev_connect = None
        self._outbox = []
        self._sending = None

    @property
    def connected(self):
        return self._ws is not None and not self._ws.closed

    def send(self, msg, binary=True):
        if not self.connected:
            return
        # UV overlays and texture lists are replaceable snapshots.
        if binary and msg[:1] in (b'M', b'L'):
            self._outbox = [(m,b) for m,b in self._outbox if not b or m[:1] != msg[:1]]
        if len(self._outbox) >= 128:
            raise RuntimeError(rpt('Aseprite is not receiving updates. Reconnect'))
        self._outbox.append((msg, binary))
        if self._sending is None or self._sending.done():
            self._sending = async_loop.spawn(self._send_pending())

    async def _send_pending(self):
        while self._outbox and self.connected:
            msg, binary = self._outbox.pop(0)
            if binary:
                await self._ws.send_bytes(msg)
            else:
                await self._ws.send_str(msg)

    def start(self):
        async def start():
            self.ev_connect = asyncio.Event()
            server = web.Server(self._receive)
            self._runner = web.ServerRunner(server, shutdown_timeout=1.0)
            await self._runner.setup()
            try:
                self._site = web.TCPSite(self._runner, self.host, self.port)
                await self._site.start()
            except Exception:
                await self._runner.cleanup()
                self._runner = self._site = None
                raise
        async_loop.run_blocking(start())
        async_loop.ensure_async_loop()

    def stop(self):
        async def stop():
            if self._ws is not None:
                await self._ws.close()
            if self._runner is not None:
                await self._runner.cleanup()
            self._ws = self._runner = self._site = None
            self._outbox.clear()
        try:
            async_loop.run_blocking(stop(), timeout=3.0)
        finally:
            if addon.watch:
                addon.watch.stop()
                addon.watch = None
            addon.active_sprite = None
            async_loop.erase_async_loop()
            util.refresh()

    async def _receive(self, request):
        from .dispatch import updates, MAX_BYTES
        if self.connected:
            raise web.HTTPConflict(text=rpt('Another Aseprite connection is already in use'))
        ws = web.WebSocketResponse(max_msg_size=MAX_BYTES, compress=False, timeout=1.0)
        self._ws = ws
        try:
            await ws.prepare(request)
            addon.handlers._messages['g'].cache.clear()
            for ident in ('G','g'):
                handler=addon.handlers._messages[ident]
                if hasattr(handler,'_atlases'):
                    handler._atlases.clear()
            await ws.send_bytes(b'V' + (27).to_bytes(2, 'little'))
            await ws.send_bytes(encode.texture_list(addon.state.identifier, addon.texture_list))
            self.ev_connect.set()
            addon.connection_message = 'Connected'
            if addon.prefs.uv_sync_auto:
                addon.watch = UVWatch()
                addon.watch.start()
            util.refresh()
            from time import monotonic
            slice_start = monotonic()
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.BINARY:
                    try:
                        await addon.handlers.process(msg.data)
                    except Exception as exc:
                        updates.error = str(exc)
                        print('Pribambase:', exc)
                        self.send(b'R')
                        util.refresh()
                elif msg.type == aiohttp.WSMsgType.ERROR:
                    updates.error = str(ws.exception())
                if monotonic() - slice_start >= 0.008:
                    await asyncio.sleep(0)
                    slice_start = monotonic()
        finally:
            if self._ws is ws:
                self._ws = None
                self._outbox.clear()
                if addon.watch:
                    addon.watch.stop()
                    addon.watch = None
                addon.active_sprite = None
                addon.connection_message = 'Waiting for Aseprite'
                util.refresh()
        return ws


class UVWatch:
    running = None
    PERIOD = 0.1

    def __init__(self):
        self._timer = self.timer_callback
        self.last_hash = None
        self.scene_hash = None
        self.lines = frozenset()
        self.dirty = True
        self.send_pending = False
        self.last_check = self.last_send = 0.0

    def start(self):
        if self.__class__.running:
            self.__class__.running.stop()
        self.__class__.running = self
        self.resend()
        bpy.app.timers.register(self._timer, first_interval=0.1)

    def stop(self):
        if bpy.app.timers.is_registered(self._timer):
            bpy.app.timers.unregister(self._timer)
        if self.__class__.running is self:
            self.__class__.running = None

    def resend(self):
        self.dirty = True
        self.send_pending = True

    def meshes(self, context):
        objects = [o for o in context.view_layer.objects if o.type == 'MESH' and o.select_get()]
        active = context.view_layer.objects.active
        if active and active.type == 'MESH':
            objects.append(active)
        return list({o.data.as_pointer(): o.data for o in objects}.values())

    def update_lines(self, context):
        lines = frozenset(line for mesh in self.meshes(context) for line in uv_lines(mesh, only_selected=not context.scene.tool_settings.use_uv_select_sync))
        changed = lines != self.lines or self.last_hash is None
        self.lines = lines
        self.last_hash = hash(lines)
        self.dirty = False
        return changed

    def update_scene(self):
        state = addon.state
        context = bpy.context
        meshes = tuple((m.as_pointer(), m.uv_layers.active_index) for m in self.meshes(context))
        value = (addon.active_sprite, *state.uv_color, state.uv_is_relative, state.uv_scale, *state.uv_size, state.uv_weight, meshes, context.scene.tool_settings.use_uv_select_sync)
        changed = value != self.scene_hash
        self.scene_hash = value
        return changed

    def timer_callback(self):
        from time import monotonic
        if self.__class__.running is not self or not addon.connected:
            return None
        context = bpy.context
        if context.window_manager.is_interface_locked:
            return self.PERIOD
        state = addon.state
        image = addon.active_sprite_image
        if state.uv_watch == 'NEVER' or image is None or 'SHOW_UV' not in image.sb_props.sync_flags:
            return self.PERIOD
        if state.uv_watch == 'SHOWN' and not self.active_sprite_open(context):
            return self.PERIOD
        now = monotonic()
        scene_changed = self.update_scene()
        # Geometry updates invalidate immediately; occasional fallback covers
        # edit selection changes which do not always publish a depsgraph update.
        if self.dirty or scene_changed or now - self.last_check >= 0.75:
            changed = self.update_lines(context)
            self.last_check = now
            self.send_pending = self.send_pending or changed or scene_changed
        if self.send_pending and now - self.last_send >= addon.prefs.debounce:
            size = tuple(state.uv_size)
            if state.uv_is_relative:
                size = tuple(max(1, min(8192, int(v * state.uv_scale))) for v in image.size)
            try:
                bpy.ops.pribambase.uv_send(size=size, color=state.uv_color, weight=state.uv_weight, use_cached_lines=True)
                self.send_pending = False
                self.last_send = now
            except Exception as exc:
                from .dispatch import updates
                updates.error = rpt('UV sync: {}').format(exc)
                self.last_send = now
        return self.PERIOD

    def active_sprite_open(self, context):
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    image = area.spaces.active.image
                    if image and image.sb_props.sync_name == addon.active_sprite:
                        return True
        return False


class SB_OT_server_start(bpy.types.Operator):
    bl_idname = "pribambase.server_start"
    bl_label = "Open Connection"
    bl_description = "Begin accepting connections from Aseprite"


    @classmethod
    def poll(self, ctx):
        return not addon.server_up


    def execute(self, context):
        try:
            addon.start_server()
        except Exception as exc:
            self.report({'ERROR'}, rpt("Could not start the connection: {}").format(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class SB_OT_server_stop(bpy.types.Operator):
    bl_idname = "pribambase.server_stop"
    bl_label = "Close Connection"
    bl_description = "Disconnect and stop accepting connections from Aseprite"


    @classmethod
    def poll(self, ctx):
        return addon.server_up


    def execute(self, context):
        addon.stop_server()
        return {"FINISHED"}


class SB_OT_send_texture_list(bpy.types.Operator):
    bl_idname = "pribambase.send_texture_list"
    bl_label = "Update Texture List"
    bl_description = "Update Aseprite about which textures are used in the blendfile"
    bl_options = {'INTERNAL'}


    @classmethod
    def poll(self, ctx):
        return addon.server_up


    def execute(self, context):
        if addon.connected:
            msg = encode.texture_list(addon.state.identifier, addon.texture_list)
            addon.server.send(msg)

        return {'FINISHED'}


class SB_OT_full_sync(bpy.types.Operator):
    bl_idname = "pribambase.full_sync"
    bl_label = "Full Sync"
    bl_description = "Ask Aseprite to resend the full content of the linked document and update the UV reference layer"

    @classmethod
    def poll(cls, context):
        return addon.connected

    def execute(self, context):
        from .dispatch import updates
        updates.error = ''
        addon.server.send(b'R')
        if addon.watch:
            addon.watch.resend()
        return {'FINISHED'}
