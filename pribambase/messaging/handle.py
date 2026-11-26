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
import asyncio
from types import SimpleNamespace
import re
import math
from typing import Set, Union, List, Tuple, Iterable
from . import Handler
import numpy as np
# TODO move into local methods
from .. import modify
from ..addon import addon
from .. import ase
from ..i18n import rpt


def cache_put(cache, key, value, size_of):
    """Keep recently used documents within an aggregate 256 MiB budget."""
    cache.pop(key, None)
    cache[key] = value
    while len(cache) > 1 and sum(size_of(v) for v in cache.values()) > 256 * 1024 * 1024:
        del cache[next(iter(cache))]


class Batch(Handler):
    """Process batch messages"""
    id = "["

    def parse(self, args):
        count = self.take_uint(2)
        args.messages = [self.take_data() for _ in range(count)]


    def execute(self, messages:Iterable[memoryview]):
        for m in messages:
            raise RuntimeError(rpt("Batch messages must be expanded before dispatch"))


class Image(Handler):
    id = "I"

    def parse(self, args):
        args.size = self.take_uint(2), self.take_uint(2)
        args.frame = self.take_uint(2)
        args.flags = self.take_sync_flags()
        args.name = self.take_str()
        args.data = np.frombuffer(self.take_data(), dtype=np.ubyte)

    def execute(self, *, size:Tuple[int, int], frame:int, flags:Set[str], name:str, data:np.array):
        if min(size) < 1 or len(data) != size[0] * size[1] * 4:
            raise ValueError(rpt('Invalid RGBA image size'))
        modify.image(size[0], size[1], name, frame, flags, data)


class Spritesheet(Handler):
    """Change textures' sources when aseprite saves the file under a new name"""
    id = 'G'

    def take_tag(self):
        name = self.take_str()
        start = self.take_uint(4)
        end = self.take_uint(4)
        repeats = self.take_uint(4)
        ani_dir = self.take_uint(1)
        return (name, start, end, repeats, ani_dir)


    def parse(self, args):
        args.size = self.take_uint(2), self.take_uint(2)
        args.name = self.take_str()
        args.start = self.take_sint(4)
        args.length = self.take_count()
        args.current_frame = self.take_uint(4)
        args.frames = [self.take_frame() for _ in range(args.length)]
        _ntags = self.take_count()
        args.current_tag = self.take_str()
        args.tags = [self.take_tag() for _ in range(_ntags)]
        args.images = [self.take_data() for _ in range(args.length)]


    def execute(self, *, size:Tuple[int, int], name:str, start:int, length:int, frames:List[int], tags:List[Tuple], current_frame:int, current_tag:str, images:List[np.array]):
        if length < 1 or min(size) < 1 or len(images) != length or not 0 <= current_frame < length:
            raise ValueError(rpt('Invalid animation size or current frame'))
        if any(len(p) != size[0] * size[1] * 4 for p in images):
            raise ValueError(rpt('Invalid pixel data in animation frames'))
        count_x = math.ceil(length ** 0.5)
        count_y = math.ceil(length / count_x)
        w, h = size
        if (w+2)*(h+2)*count_x*count_y*4 > 256 * 1024 * 1024:
            raise ValueError(rpt('The animation spritesheet exceeds the 256 MiB limit'))
        if not hasattr(self, '_atlases'):
            self._atlases = {}
        previous = self._atlases.get(name)
        signature = (size, length)
        if previous and previous[0] == signature:
            sheet_data, old_images = previous[1:]
        else:
            sheet_data = np.zeros(((h+2)*count_y, (w+2)*count_x, 4), dtype=np.uint8)
            old_images = [None]*length
        for index, pixels in enumerate(images):
            if old_images[index] is pixels:
                continue
            frame = np.frombuffer(pixels, dtype=np.uint8).reshape(h,w,4)
            x, y = index % count_x, index // count_x
            sheet_data[y*(h+2):(y+1)*(h+2), x*(w+2):(x+1)*(w+2)] = np.pad(frame, ((1,1),(1,1),(0,0)), mode='edge')
        cache_put(self._atlases, name, (signature, sheet_data, list(images)), lambda v: v[1].nbytes + sum(len(p) for p in v[2]))
        pixels_2d = sheet_data.reshape((h+2)*count_y, (w+2)*count_x*4)
        modify.spritesheet(size, (count_x, count_y), name, start, frames, tags, current_frame, current_tag, pixels_2d)


class Frame(Handler):
    """Change sprite frame without changing data"""
    id = "F"

    def parse(self, args):
        args.frame = self.take_uint(4)
        args.name = self.take_str()
        args.start = self.take_sint(4)
        nframes = self.take_count()
        args.frames = [self.take_frame() for _ in range(nframes)]


    def execute(self, frame:int, name:str, start:int, frames:List[Tuple[int, int]]):
        if not frames:
            raise ValueError(rpt('An animation needs at least one frame'))
        modify.frame(name, frame, start, frames)


class ImageLayers(Handler):
    """static image with separate layers"""
    id = "L"

    def take_group(self):
        name = self.take_str()
        return (name,)
    

    def take_layer(self):
        idx = self.take_uint(4)
        blend = self.take_uint(2)
        ase.BlendMode(blend)  # Validate without leaking Enum objects into metadata.
        opacity = self.take_uint(2)
        group = self.take_uint(2)
        x = self.take_sint(2)
        y = self.take_sint(2)
        w = self.take_uint(2)
        h = self.take_uint(2)
        name = self.take_str()
        pixels = self.take_data()
        return (idx, blend, opacity, group, x, y, w, h, name, pixels)


    def parse(self, args):
        args.width = self.take_uint(2)
        args.height = self.take_uint(2)
        args.name = self.take_str()
        args.flags = self.take_sync_flags()
        ngroups = self.take_count()
        nlayers = self.take_count()
        args.groups = [self.take_group() for _ in range(ngroups)]
        args.layers = [self.take_layer() for _ in range(nlayers)]
    

    def execute(self, width:int, height:int, name:str, flags:Set[str], groups:List[Tuple], layers:List[Tuple]):
        if width < 1 or height < 1 or any(len(layer[-1]) != layer[6] * layer[7] * 4 for layer in layers):
            raise ValueError(rpt('Invalid layer size, or the required RGB layer data was not received'))
        modify.image_layers(width, height, name, flags, groups, layers)


class ChangeName(Handler):
    """Change textures' sources when aseprite saves the file under a new name"""
    id = "C"

    def parse(self, args):
        args.old_name = self.take_str()
        args.new_name = self.take_str()


    def execute(self, *, old_name, new_name):
        # avoid having identical sb_source on several images
        for img in bpy.data.images:
            if old_name in (img.sb_props.source_abs, img.filepath, img.name):
                img.sb_props.source_set(new_name)

                if re.search(r"\.(?:png|jpg|jpeg|bmp|tga)$", new_name):
                    img.filepath_raw = new_name
                else:
                    img.filepath_raw = ""

        for group in bpy.data.node_groups:
            if group.type == 'SHADER' and group.sb_props.source_abs == old_name:
                group.sb_props.source_set(new_name)
        for image in bpy.data.images:
            if image.get('_pb_source') == old_name:
                image['_pb_source'] = new_name
        patches = self._handlers._messages.get('g')
        if patches and old_name in patches.cache:
            patches.cache.pop(old_name, None)
        if addon.connected:
            bpy.ops.pribambase.send_texture_list()


class NewTexture(Handler):
    id = "O"

    def parse(self, args):
        args.name = self.take_str()
        args.path = self.take_str()
        flags = self.take_sync_flags()
        args.sheet = 'SHEET' in flags
        args.layers = 'LAYERS' in flags

    def execute(self, *, name:str, path:str, sheet:bool, layers:bool):
        bpy.ops.pribambase.new_texture(name=name, path=path, sheet=sheet, layers=layers)


class ActiveSprite(Handler):
    """Aseprite's workspace state"""
    id = "A"

    def parse(self, args):
        name = self.take_str()
        args.name = name and name or None

    def execute(self, name:Union[str, None]):
        addon.active_sprite = name
        if addon.watch:
            addon.watch.resend()

class SpritesheetPatch(Spritesheet):
    """Partial wire frames become an immutable complete queued snapshot."""
    id = 'g'

    def __init__(self, handlers):
        super().__init__(handlers)
        self.cache = {}

    def parse(self, args):
        args.size = self.take_uint(2), self.take_uint(2)
        args.name = self.take_str()
        args.start = self.take_sint(4)
        args.length = self.take_count()
        args.current_frame = self.take_uint(4)
        args.frames = [self.take_frame() for _ in range(args.length)]
        ntags = self.take_count()
        args.current_tag = self.take_str()
        args.tags = [self.take_tag() for _ in range(ntags)]
        args.full = self.take_bool()
        changed = self.take_count()
        args.patches = [(self.take_uint(4), self.take_data()) for _ in range(changed)]

    def snapshot(self, args):
        signature = args.size, args.length
        if args.length < 1 or min(args.size) < 1 or not 0 <= args.current_frame < args.length:
            raise ValueError(rpt('Invalid animation size'))
        if args.length * args.size[0] * args.size[1] * 4 > 256 * 1024 * 1024:
            raise ValueError(rpt('The animation exceeds the 256 MiB limit. Use smaller frames'))
        previous = self.cache.get(args.name)
        if args.full:
            images = [None] * args.length
        elif previous is not None and previous[0] == signature:
            images = list(previous[1])
        else:
            raise ValueError(rpt('The full animation data is missing. Press "Full Sync"'))
        for index, pixels in args.patches:
            if index >= args.length or len(pixels) != args.size[0] * args.size[1] * 4:
                raise ValueError(rpt('Invalid incremental animation update'))
            images[index] = bytes(pixels)  # Do not retain the entire old wire packet.
        if any(p is None for p in images):
            raise ValueError(rpt('The full animation data is incomplete'))
        cache_put(self.cache, args.name, (signature, images), lambda v: sum(len(p) for p in v[1]))
        data = vars(args).copy()
        del data['full'], data['patches']
        return SimpleNamespace(**data, images=images)
