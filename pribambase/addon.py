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

import bpy

from .messaging import Handlers
from .i18n import rpt

from typing import TYPE_CHECKING, Union, List, Set, Tuple
if TYPE_CHECKING:
    from .sync import Server
    from .props import SB_Preferences, SB_State


class Addon:
    def __init__(self):
        self.handlers = Handlers()
        self._server = None
        self.watch = None
        self.active_sprite = None
        # English status; the panel translates it when drawing
        self.connection_message = 'Off'
        self.ase_needs_update = False # in addition to above, it's update, not install


    @property
    def prefs(self) -> 'SB_Preferences':
        """Get typed addon settings"""
        return bpy.context.preferences.addons[__package__].preferences


    @property
    def state(self) -> 'SB_State':
        """Get typed scene settings"""
        return bpy.context.scene.sb_state


    def start_server(self):
        """Start server instance"""
        if self._server:
            raise RuntimeError(rpt("A server is already created at {}:{}").format(self._server.host, self._server.port))

        host = "localhost" if self.prefs.localhost else "0.0.0.0"

        from .sync import Server
        server = Server(host, addon.prefs.port)
        try:
            server.start()
        except Exception:
            self.connection_message = 'Connection failed'
            from . import async_loop
            async_loop.erase_async_loop()
            raise
        self._server = server
        self.connection_message = 'Waiting for Aseprite'


    def stop_server(self):
        """Stop server instance"""
        if self._server is not None:
            try:
                self._server.stop()
            finally:
                self._server = None
                self.connection_message = 'Off'


    @property
    def server(self) -> 'Server':
        return self._server


    @property
    def server_up(self) -> bool:
        return self._server is not None


    @property
    def connected(self) -> bool:
        return self._server and self._server.connected


    @property
    def active_sprite_image(self) -> Union[bpy.types.Image, None]:
        return next((img for img in bpy.data.images if img.sb_props.sync_name == self.active_sprite), None)


    @property
    def texture_list(self) -> List[Tuple[str, Set[str]]]:
        layers = []

        for grp in bpy.data.node_groups:
            if grp.type == 'SHADER' and grp.sb_props.source:
                layers.append((grp.sb_props.sync_name, grp.sb_props.sync_flags))

        images = [(img.sb_props.sync_name, img.sb_props.sync_flags) for img in bpy.data.images if not img.sb_props.is_layer and not img.sb_props.is_sheet and img.type not in {'RENDER_RESULT', 'COMPOSITING'}]
        return [*images, *layers]

    @property
    def uv_offset_origin(self) -> bpy.types.Object:
        try:
            return bpy.data.objects["~PribambaseDriverOrigin"]
        except KeyError:
            obj:bpy.types.Object = bpy.data.objects.new("~PribambaseDriverOrigin", None)
            obj.use_fake_user = True
            obj.lock_location = [True, True, True] # just in case
            return obj


addon = Addon()

from .messaging import handle
handlers = addon.handlers
handlers.add(handle.Batch)
handlers.add(handle.Image)
handlers.add(handle.ImageLayers)
handlers.add(handle.Spritesheet)
handlers.add(handle.SpritesheetPatch)
handlers.add(handle.Frame)
handlers.add(handle.ChangeName)
handlers.add(handle.NewTexture)
handlers.add(handle.ActiveSprite)