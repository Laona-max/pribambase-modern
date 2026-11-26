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
import bmesh
import gpu
if bpy.app.version < (3, 5, 0):
    import bgl
from mathutils import Matrix
from gpu_extras.batch import batch_for_shader
import numpy as np
from os import path

from .messaging import encode
from . import util
from . import layers
from . import modify
from .layers import find_tree, update_color_outputs
from .addon import addon
from .util import image_nodata
from .setup import SB_OT_launch
from .i18n import CONTEXT, iface, rpt

from typing import Tuple, Generator
from types import SimpleNamespace

COLOR_MODES = [
    ('rgba', "RGBA", "32-bit color with transparency. If not sure, pick this one"),
    ('indexed', "Indexed", "Palettized image with arbitrary palette"),
    ('gray', "Grayscale", "Palettized with 256 levels of gray")]

_SYNC_ANIMATION = ("If checked, sync the entire animation to Blender as a spritesheet image; if not, only send the current "
                   "frame. Same as the Animation switch in Aseprite's sync popup")
_SYNC_LAYERS = ("If checked, sync layers to Blender separately, and generate a node group to combine them; otherwise, "
                "sync the flattened sprite to a single image. Same as the Layers switch in Aseprite's sync popup")


def uv_lines(mesh, only_selected=True):
    """Read current edit UVs without copying or mutating the user's mesh."""
    owned = not mesh.is_editmode
    bm = bmesh.new() if owned else bmesh.from_edit_mesh(mesh)
    try:
        if owned:
            bm.from_mesh(mesh)
        uv = bm.loops.layers.uv.active
        if uv is None:
            return
        for face in bm.faces:
            if only_selected and not face.select:
                continue
            for loop in face.loops:
                a = loop[uv].uv.to_tuple()
                b = loop.link_loop_prev[uv].uv.to_tuple()
                yield (a,b) if a <= b else (b,a)
    finally:
        if owned:
            bm.free()


def launch_ase():
    if not addon.connected:
        return 'FINISHED' in bpy.ops.pribambase.launch(wait_connect=True)
    return True


class SB_OT_uv_send(bpy.types.Operator):
    bl_idname = "pribambase.uv_send"
    bl_label = "Send UV (manual)"
    bl_description = "Show UV in Aseprite"

    use_cached_lines: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    size: bpy.props.IntVectorProperty(
        name="Resolution",
        description="The size for the created UVMap. The image is scaled to the size of the sprite",
        size=2,
        min=1,
        max=65535,
        default=(128, 128))

    color: bpy.props.FloatVectorProperty(
        name="Color",
        description="Color to draw the UVs with",
        size=4,
        min=0.0,
        max=1.0,
        default=(0.0, 0.0, 0.0, 1.0),
        subtype='COLOR')

    weight: bpy.props.FloatProperty(
        name="Thickness",
        description="Thickness of the UV map lines at its original resolution",
        min=0,
        max=65535,
        default=1)


    @classmethod
    def poll(self, context):
        return addon.connected


    def setup_bgl(self):
        # might not be needed later on. linux driver bug or something; see #21
        bgl.glClearColor(0.0, 0.0, 0.0, 0.0)
        bgl.glClear(bgl.GL_COLOR_BUFFER_BIT)

        bgl.glEnable(bgl.GL_BLEND)
        bgl.glBlendFunc(bgl.GL_SRC_ALPHA, bgl.GL_ONE_MINUS_SRC_ALPHA)
        bgl.glLineWidth(self.weight)

        bgl.glDisable(bgl.GL_BLEND)
        bgl.glDisable(bgl.GL_LINE_SMOOTH)
        bgl.glHint(bgl.GL_LINE_SMOOTH_HINT, bgl.GL_FASTEST)


    def execute(self, context):
        w, h = self.size

        lines = self.color[0:3] + (1.0,)
        nbuf = np.zeros((h, w, 4), dtype=np.uint8)

        if w * h > 8192 * 8192:
            raise ValueError(rpt('The UV reference layer exceeds the 8192 × 8192 pixel area limit'))
        if addon.watch:
            if not self.use_cached_lines or addon.watch.dirty:
                addon.watch.update_lines(context)
            edges = addon.watch.lines
        else:
            objects = [o for o in context.view_layer.objects if o.select_get() and o.type == 'MESH']
            active = context.view_layer.objects.active
            if active and active.type == 'MESH':
                objects.append(active)
            meshes = {o.data.as_pointer():o.data for o in objects}.values()
            edges = set(line for mesh in meshes for line in uv_lines(mesh, only_selected=not context.scene.tool_settings.use_uv_select_sync))
        if edges:
            offscreen = gpu.types.GPUOffScreen(w, h)
            old_blend = gpu.state.blend_get()
            old_depth = gpu.state.depth_test_get()
            try:
                coords = [(x, y, 0.0) for edge in edges for x, y in edge]
                # gpu.state.line_width_set() is ignored by the Metal backend
                # (macOS), so widths above 1 px need the polyline shader.
                shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
                batch = batch_for_shader(shader, 'LINES', {'pos': coords})
                with offscreen.bind():
                    fb = gpu.state.active_framebuffer_get()
                    fb.clear(color=(0,0,0,0))
                    gpu.state.blend_set('ALPHA')
                    gpu.state.depth_test_set('NONE')
                    with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
                        gpu.matrix.load_matrix(Matrix.Identity(4))
                        projection = Matrix.Translation((-1.0 + 1.0 / w, 1.0 + 1.0 / h, 0.0)) @ Matrix.Diagonal((2.0, -2.0, 1.0)).to_4x4()
                        gpu.matrix.load_projection_matrix(projection)
                        shader.bind()
                        shader.uniform_float('color', lines)
                        shader.uniform_float('viewportSize', (w, h))
                        shader.uniform_float('lineWidth', max(1.0, self.weight))
                        # Pixel-art reference: solid pixels, no anti-aliased fringe.
                        shader.uniform_bool('lineSmooth', False)
                        batch.draw(shader)
                    buffer = fb.read_color(0, 0, w, h, 4, 0, 'UBYTE')
                    nbuf = np.asarray(buffer, dtype=np.uint8).reshape(h,w,4).copy()
            finally:
                gpu.state.blend_set(old_blend)
                gpu.state.depth_test_set(old_depth)
                offscreen.free()

        # send data
        msg = encode.uv_map(
            size=(w, h),
            pixels=nbuf.tobytes(),
            layer=addon.prefs.uv_layer,
            name=addon.active_sprite or "",
            opacity=int(self.color[3] * 255))

        addon.server.send(msg)

        return {"FINISHED"}


    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


class SB_OT_uv_send_ui(bpy.types.Operator):
    """Hack that forwards to `pribambase.send_uv`. Used to disable the button in the UI, but allows 
       to keep using `pribambase.send_uv` in the code for automatic sync - hence, it shouldn't fail
       at mode check. FIXME: make this less sloppy."""
    bl_idname = "pribambase.uv_send_ui"
    bl_label = "Send UV (manual)"
    bl_description = "Show UV in Aseprite"

    @classmethod
    def poll(self, context):
        return addon.connected and addon.state.uv_watch == 'NEVER'
    
    def invoke(self, context, event):
        bpy.ops.pribambase.uv_send('INVOKE_DEFAULT')
        return {'CANCELLED'}


class SB_OT_sprite_open(bpy.types.Operator):
    bl_idname = "pribambase.sprite_open"
    bl_label = "Open..."
    bl_description = "Set up a texture from a file using Aseprite"
    bl_options = {'UNDO'}


    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    relative: bpy.props.BoolProperty(name="Relative Path", description="Select the file relative to blend file")
    sheet: bpy.props.BoolProperty(name="Sync Animation", description=_SYNC_ANIMATION)
    layers: bpy.props.BoolProperty(options={'HIDDEN'}, name="Sync Layers", description=_SYNC_LAYERS)

    # dialog settings
    filter_glob: bpy.props.StringProperty(default="*.ase;*.aseprite;*.bmp;*.flc;*.fli;*.gif;*.ico;*.jpeg;*.jpg;*.pcx;*.pcc;*.png;*.tga;*.webp", options={'HIDDEN'})
    use_filter: bpy.props.BoolProperty(default=True, options={'HIDDEN'})


    @classmethod
    def poll(self, context):
        return addon.connected or SB_OT_launch.poll(context)


    def execute(self, context):
        if not launch_ase():
            return {'CANCELLED'}

        _, name = path.split(self.filepath)

        self.__class__._last_relative = self.relative
        
        bpy.ops.pribambase.sprite_stub(name=name, source=self.filepath, layers=self.layers, sheet=self.sheet, path_relative='RELATIVE' if self.relative else 'ABSOLUTE')

        # switch to the image in the editor
        if not self.layers and context and context.area and context.area.type == 'IMAGE_EDITOR':
            img = next(i for i in bpy.data.images if i.sb_props.source_abs == self.filepath)
            context.area.spaces.active.image = img

        flags = set()
        if self.sheet:
            flags.add('SHEET')
        if self.layers:
            flags.add('LAYERS')
        msg = encode.sprite_open(name=self.filepath, flags=flags)
        addon.server.send(msg)

        return {'FINISHED'}


    def invoke(self, context, event):
        self.invoke_context = context

        # TODO  I have a feeling blender already has a solution but can't seem to find it
        if not hasattr(self.__class__, "_last_relative"):
            self.__class__._last_relative = addon.prefs.use_relative_path
        self.relative = self.__class__._last_relative

        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class SB_OT_sprite_stub(bpy.types.Operator):
    bl_description = "Prepare placeholder sprite that awaits data from Aseprite later. Does not require a connection"
    bl_idname = "pribambase.sprite_stub"
    bl_label = "Stub Sprite"
    bl_options = {'INTERNAL'}
    
    name:bpy.props.StringProperty(description="Datablock name. Shall not be empty")
    source:bpy.props.StringProperty(description="Sprite filepath or identifier. Shall not be empty")
    layers:bpy.props.BoolProperty(default=False)
    sheet:bpy.props.BoolProperty(default=False)
    path_relative:bpy.props.EnumProperty(items=(('DEFAULT', "", ""), ('RELATIVE', "", ""), ('ABSOLUTE', "", "")), default='DEFAULT')
    
    def execute(self, context):
        # TODO implement and remove
        if self.layers and self.sheet:
            raise NotImplementedError
        
        if not self.name or not self.source:
            raise RuntimeError

        created = False
        
        if self.layers:
            try:
                # we might have this image opened already
                img = next(g for g in bpy.data.node_groups if g.type == 'SHADER' and g.sb_props.source_abs == self.source)
            except StopIteration:
                # create a stub that will be filled after receiving data
                with util.pause_depsgraph_updates():
                    img = bpy.data.node_groups.new(self.name, 'ShaderNodeTree')
                    update_color_outputs(img, [])
                    created = True
        else:
            try:
                # we might have this image opened already
                img = next(i for i in bpy.data.images if i.sb_props.source_abs == self.source)
            except StopIteration:
                # create a stub that will be filled after receiving data
                with util.pause_depsgraph_updates():
                    img = bpy.data.images.new(self.name, 1, 1, alpha=True)
                    img.sb_props.needs_save = True
                    util.pack_empty_png(img)
                    created = True
        
        if created:
            if self.path_relative == 'DEFAULT':
                img.sb_props.source_set(self.source)
            else:
                img.sb_props.source_set(self.source, self.path_relative == 'RELATIVE')

        flags = set()
        if self.sheet:
            flags.add('SHEET')
        if self.layers:
            flags.add('LAYERS')
        img.sb_props.sync_flags = flags

        return {'FINISHED'}
        

class SB_OT_sprite_new(bpy.types.Operator):
    bl_idname = "pribambase.sprite_new"
    bl_label = "New"
    bl_description = "Set up a new texture using Aseprite"
    bl_options={'UNDO'}

    sprite: bpy.props.StringProperty(
        name="Name",
        description="Name of the texture. It will also be displayed on the tab in Aseprite until you save the file",
        default="Sprite")

    size: bpy.props.IntVectorProperty(
        name="Size",
        description="Size of the created canvas",
        default=(128, 128),
        size=2,
        min=1,
        max=65535)

    mode: bpy.props.EnumProperty(
        name="Color Mode",
        description="Color mode of the created sprite",
        items=COLOR_MODES,
        default='rgba')
    
    sheet: bpy.props.BoolProperty(
        name="Sync Animation",
        description=_SYNC_ANIMATION)

    layers: bpy.props.BoolProperty(
        options={'HIDDEN'}, # experimental - probably will be removed later
        name="Sync Layers",
        description=_SYNC_LAYERS)


    @classmethod
    def poll(self, context):
        return addon.connected or SB_OT_launch.poll(context)


    def execute(self, context):
        if not launch_ase():
            return {'CANCELLED'}

        if not self.sprite:
            self.report({'ERROR'}, rpt("The sprite must have a name"))
            return {'CANCELLED'}

        # create a stub that will be filled after receiving data
        with util.pause_depsgraph_updates():
            img = bpy.data.images.new(self.sprite, 1, 1, alpha=True)
            img.sb_props.needs_save = True
            util.pack_empty_png(img)
        # switch to it in the editor
        if context.area.type == 'IMAGE_EDITOR':
            context.area.spaces.active.image = img

        mode = 0
        for i,m in enumerate(COLOR_MODES):
            if m[0] == self.mode:
                mode = i
        
        flags = set()
        if self.sheet:
            flags.add('SHEET')
        if self.layers:
            flags.add('LAYERS')

        msg = encode.sprite_new(
            name=img.name,
            size=self.size,
            flags=flags,
            mode=mode)

        addon.server.send(msg)

        return {'FINISHED'}


    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


def material_images(context):
    """Images in the current material, including nested shader groups."""
    material = getattr(context, 'material', None)
    if material is None:
        obj = getattr(context, 'active_object', None)
        material = obj.active_material if obj else None
    if material is None or not material.use_nodes:
        return []
    result, seen_trees, seen_images = [], set(), set()

    def visit(tree):
        if tree.as_pointer() in seen_trees:
            return
        seen_trees.add(tree.as_pointer())
        nodes = sorted(tree.nodes, key=lambda node: (node != tree.nodes.active, not any(s.is_linked for s in node.outputs)))
        for node in nodes:
            if node.type == 'TEX_IMAGE' and node.image and node.image.as_pointer() not in seen_images:
                seen_images.add(node.image.as_pointer())
                result.append(node.image)
            elif node.type == 'GROUP' and node.node_tree:
                visit(node.node_tree)
    visit(material.node_tree)
    return result


def uv_material(context):
    """Use the active/uniquely selected face material without changing selection."""
    obj = context.active_object
    if not obj or obj.type != 'MESH':
        return None
    index = obj.active_material_index
    if obj.data.is_editmode:
        bm = bmesh.from_edit_mesh(obj.data)
        face = bm.faces.active
        if face and face.select and not face.hide:
            index = face.material_index
        else:
            selected = set()
            for face in bm.faces:
                if face.select and not face.hide:
                    selected.add(face.material_index)
                    if len(selected) > 1:
                        break
            if len(selected) == 1:
                index = next(iter(selected))
    return obj.material_slots[index].material if index < len(obj.material_slots) else None


def uv_image_candidates(context):
    """Return this material's images and a preferred image when unambiguous."""
    material = uv_material(context)
    images = material_images(SimpleNamespace(material=material))
    if not images:
        return images, None
    tree, seen = material.node_tree, set()
    while tree and tree.as_pointer() not in seen:
        seen.add(tree.as_pointer())
        node = tree.nodes.active
        if node and node.type == 'TEX_IMAGE' and node.image:
            return images, node.image
        tree = node.node_tree if node and node.type == 'GROUP' else None
    if len(images) == 1:
        return images, images[0]
    return images, uv_color_image(material)


def uv_color_image(material):
    """Find a unique surface-color image, excluding normal maps/unused outputs.

    Complex groups and muted nodes stay explicit choices rather than guessing
    which internal route is used. Active image/group selection still takes priority.
    """
    stack = [(n.inputs.get('Surface'), True) for n in material.node_tree.nodes
             if n.type == 'OUTPUT_MATERIAL' and n.is_active_output]
    images, seen = {}, set()
    while stack:
        socket, shader = stack.pop()
        if socket is None or socket.is_unavailable:
            continue
        key = (socket.as_pointer(), shader)
        if key in seen:
            continue
        seen.add(key)
        for link in socket.links:
            if not link.is_valid or link.is_muted:
                continue
            node = link.from_node
            if node.type in {'GROUP', 'GROUP_INPUT'} or node.mute:
                return None
            if shader:
                color = node.inputs.get('Base Color') if node.type == 'BSDF_PRINCIPLED' else node.inputs.get('Color')
                if color is not None:
                    stack.append((color, False))
                else:
                    stack.extend((s, True) for s in node.inputs if s.type == 'SHADER')
            elif node.type == 'TEX_IMAGE':
                if node.image:
                    images[node.image.as_pointer()] = node.image
            else:
                stack.extend((s, False) for s in node.inputs if s.enabled)
    return next(iter(images.values())) if len(images) == 1 else None


class SB_OT_uv_image_match(bpy.types.Operator):
    bl_idname = "pribambase.uv_image_match"
    bl_label = "Match Texture"
    bl_description = ("Show the material texture of the selected object or faces. Prefers the active Image Texture node "
                      "and does not need Aseprite")

    image_name: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(context.area and context.area.type == 'IMAGE_EDITOR' and obj and obj.type == 'MESH')

    def execute(self, context):
        images, preferred = uv_image_candidates(context)
        image = next((img for img in images if img.name == self.image_name), None) if self.image_name else preferred
        if image is None:
            if images:
                message = rpt('This material has several textures. Press "Match Texture" to choose one')
            else:
                message = rpt('The material of the selected object or faces has no image texture')
            self.report({'WARNING'}, message)
            return {'CANCELLED'}
        # A local editor operation: retain pinning, other editors, UVs and nodes.
        context.space_data.image = image
        context.area.tag_redraw()
        return {'FINISHED'}

    def invoke(self, context, event):
        images, preferred = uv_image_candidates(context)
        if self.image_name or preferred or not images:
            return self.execute(context)
        names = [img.name for img in images]

        def draw(menu, context):
            menu.layout.operator_context = 'EXEC_DEFAULT'
            for name in names:
                menu.layout.operator(SB_OT_uv_image_match.bl_idname, text=name, translate=False, icon='IMAGE_DATA').image_name = name

        context.window_manager.popup_menu(draw, title=iface('Choose a Texture of This Material'), icon='IMAGE_DATA')
        return {'FINISHED'}


def edit_target(image):
    """Resolve an atlas/layer helper to the original editable document."""
    if image.sb_props.is_sheet:
        image = next((i for i in bpy.data.images if i.sb_props.sheet == image), image)
    if image.sb_props.is_layer:
        tree = find_tree(image)
        if tree and tree.sb_props.source:
            return image, tree.sb_props.sync_name, set(tree.sb_props.sync_flags), True
        raise ValueError(rpt('Cannot find the source document of this layer. Open the original Aseprite file'))
    return image, image.sb_props.sync_name, set(image.sb_props.sync_flags), False


def edit_image_message(image):
    image, name, flags, layer_source = edit_target(image)
    if image.source not in {'FILE', 'GENERATED'} or image.type not in {'IMAGE', 'UV_TEST'}:
        raise ValueError(rpt('Only single images are supported here. Export movies, UDIM tiles and render results as images first'))
    native_source = path.splitext(name)[1].lower() in {'.ase', '.aseprite'}
    if path.isfile(name) and (native_source or layer_source or (not image.packed_file and not image.is_dirty)):
        return image, encode.sprite_open(name=name, flags=flags), ''
    if layer_source or 'SHEET' in flags:
        raise ValueError(rpt('Cannot find the animation or layer source file. Fix the sprite source path first, so that more than a single preview image opens'))
    if image_nodata(image) or min(image.size) < 1:
        raise ValueError(rpt('This texture has no readable pixels and its source image cannot be found'))
    width, height = image.size
    if max(width, height) > 65535 or width * height * 4 > 256 * 1024 * 1024:
        raise ValueError(rpt('The texture exceeds the sync size limit'))
    values = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(values)
    if values.size != width * height * 4:
        raise ValueError(rpt('The pixel format of this texture cannot be converted to RGBA'))
    rgba = np.nan_to_num(values.reshape(height, width, 4), nan=0.0, posinf=1.0, neginf=0.0)
    rgba = np.clip(rgba, 0.0, 1.0)
    if image.is_float and not image.colorspace_settings.is_data:
        rgb = rgba[:, :, :3]
        rgba[:, :, :3] = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(rgb, 1.0 / 2.4) - 0.055)
    pixels = np.rint(rgba[::-1] * 255).astype(np.uint8).tobytes()
    warning = rpt('The source file is not at its recorded path. Opened the pixels stored in Blender instead') if image.sb_props.source and not path.isfile(name) else ''
    return image, encode.image(name=name, size=(width, height), pixels=pixels), warning


class SB_OT_sprite_edit(bpy.types.Operator):
    bl_idname = "pribambase.sprite_edit"
    bl_label = "Open in Aseprite"
    bl_description = "Open the chosen material texture or the current image in Aseprite, linked back to the same Blender texture"

    image_name: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


    @classmethod
    def poll(self, context):
        return bool(getattr(context, 'edit_image', None) or material_images(context))


    def execute(self, context):
        img = bpy.data.images.get(self.image_name) if self.image_name else getattr(context, 'edit_image', None)
        if img is None and not self.image_name:
            candidates = material_images(context)
            if len(candidates) == 1:
                img = candidates[0]
        if img is None:
            self.report({'ERROR'}, rpt('Choose the material texture to open in the Pribambase panel'))
            return {'CANCELLED'}
        try:
            img, msg, warning = edit_image_message(img)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not launch_ase():
            return {'CANCELLED'}
        # Advertise the exact sync name before opening packed/generated pixels.
        addon.server.send(encode.texture_list(addon.state.identifier, addon.texture_list))
        addon.server.send(msg)
        if self.image_name and context.screen:
            for area in context.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    area.spaces.active.image = img
        if warning:
            self.report({'WARNING'}, warning)
        return {'FINISHED'}


class SB_OT_sprite_edit_copy(bpy.types.Operator):
    bl_idname = "pribambase.sprite_edit_copy"
    bl_label = "Edit Copy"
    bl_description = "Open copy of the image in a new file in Aseprite, without syncing"


    @classmethod
    def poll(self, context):
        return (addon.connected or SB_OT_launch.poll(context)) and \
            context.area.type == 'IMAGE_EDITOR' and not image_nodata(context.edit_image)


    def execute(self, context):
        if not launch_ase():
            return {'CANCELLED'}

        img = context.edit_image
        pixels = np.asarray(np.array(img.pixels) * 255, dtype=np.ubyte)
        pixels.shape = (img.size[1], img.size[0], 4)
        pixels = np.ravel(pixels[::-1,:,:])
        msg = encode.image(name="", size=img.size, pixels=pixels.tobytes())
        addon.server.send(msg)

        return {'FINISHED'}


def _alive(block):
    """Return the ID, or None when it has been removed meanwhile."""
    if block is None:
        return None
    try:
        block.name
    except ReferenceError:
        return None
    return block


def purge_targets(image):
    """Resolve what the purge dialog acts on from the image chosen in the editor."""
    props = image.sb_props
    if props.is_layer:
        return SimpleNamespace(sprite=None, sheet=None, layer=image, is_layer=True)
    if props.is_sheet:
        sprite = next((i for i in bpy.data.images if i.sb_props.sheet == image), None)
        return SimpleNamespace(sprite=sprite, sheet=image, layer=None, is_layer=False)
    return SimpleNamespace(sprite=image, sheet=props.sheet, layer=None, is_layer=False)


class SB_OT_sprite_purge(bpy.types.Operator):
    bl_label = "Purge"
    bl_idname = "pribambase.sprite_purge"
    bl_description = ("Erase sprite-related data created by the add-on: animation setups, actions, spritesheets or layer "
                      "images. Save a backup first")
    bl_options = {'UNDO'}


    remove_anim: bpy.props.BoolProperty(
        name="Animations",
        description="Remove animations that use the sprite (UVWarp modifier, object property, and drivers)",
        default=True)

    remove_actions: bpy.props.BoolProperty(
        name="Actions",
        description="Remove generated actions and keyframes for the sprite",
        default=True)

    remove_sheet: bpy.props.BoolProperty(
        name="Spritesheet Image",
        description="Remove spritesheet image",
         default=True)

    remove_sprite: bpy.props.BoolProperty(
        name="Sprite Image",
        description=("Remove 'view' image. All relations to other pieces of data will be erased, so data left unchecked "
                     "may have to be removed by hand later"),
        default=True)

    remove_nodes: bpy.props.BoolProperty(
        name="Node Group",
        description=("Remove node group of the sprite. All relations to other pieces of data will be erased, so data left "
                     "unchecked may have to be removed by hand later"),
        default=True)
    
    remove_cels: bpy.props.BoolProperty(
        name="Layer Images",
        description="Remove images used for separate layers",
        default=True)


    @classmethod
    def poll(cls, context):
        image = getattr(context, "edit_image", None)
        if context.mode != 'PAINT_TEXTURE' or image is None:
            return False
        props = image.sb_props
        return props.is_sheet or props.sheet or props.is_layer

    def _get_targets(self, context):
        targets = getattr(self, "_targets", None)
        if targets is None:
            targets = purge_targets(context.edit_image)
        return SimpleNamespace(sprite=_alive(targets.sprite), sheet=_alive(targets.sheet),
                               layer=_alive(targets.layer), is_layer=targets.is_layer)

    def draw(self, context):
        targets = self._get_targets(context)
        row=self.layout.split(factor=.28)
        row.label(text="Remove:", text_ctxt=CONTEXT)
        col = row.column(align=True)
        if targets.is_layer:
            col.prop(self, "remove_nodes")
            col.prop(self, "remove_cels")
        else:
            col.prop(self, "remove_sprite")
            col.prop(self, "remove_sheet")
            col.prop(self, "remove_anim")
            col.prop(self, "remove_actions")
            if targets.sprite is None:
                self.layout.label(text="The main sprite of this spritesheet is missing: only the spritesheet can be removed", text_ctxt=CONTEXT, icon='INFO')

    def execute(self, context):
        if getattr(self, "_targets", None) is None and not self.poll(context):
            self.report({'ERROR'}, rpt("Select a sprite, spritesheet or layer image in the Image Editor in Texture Paint mode"))
            return {'CANCELLED'}
        targets = self._get_targets(context)
        counts = {"animations": 0, "actions": 0, "images": 0, "node_groups": 0}

        if targets.is_layer:
            if targets.layer is None:
                self.report({'ERROR'}, rpt("The selected layer image no longer exists"))
                return {'CANCELLED'}
            tree = find_tree(targets.layer)
            if self.remove_cels:
                if tree is None:
                    cels = [targets.layer]
                else:
                    # Several nodes may share one image; remove each image once
                    # and only images this add-on marked as layer images.
                    cels = list({node.image.as_pointer(): node.image for node in tree.nodes
                                 if node.type == 'TEX_IMAGE' and node.image is not None
                                 and node.image.sb_props.is_layer}.values())
                for image in cels:
                    bpy.data.images.remove(image)
                    counts["images"] += 1
            if self.remove_nodes and tree is not None:
                bpy.data.node_groups.remove(tree)
                counts["node_groups"] += 1
        else:
            sprite, sheet = targets.sprite, targets.sheet
            if sprite is None and sheet is None:
                self.report({'ERROR'}, rpt("The selected sprite no longer exists"))
                return {'CANCELLED'}
            # Objects and actions are found through the main sprite. Without it
            # there is nothing safe to match: never compare against None, which
            # would select every unrelated object or action.
            if sprite is None and (self.remove_anim or self.remove_actions):
                self.report({'WARNING'}, rpt("The main sprite of this spritesheet is missing, so animation setups and actions were skipped. They may have to be removed by hand"))
            if sprite is not None and self.remove_anim:
                for obj in [o for o in bpy.data.objects
                            if o.library is None and o.sb_props.animation == sprite]:
                    modify.remove_sprite_animation(obj)
                    counts["animations"] += 1
            if sprite is not None and self.remove_actions:
                for action in [a for a in bpy.data.actions
                               if a.library is None and a.sb_props.sprite == sprite]:
                    bpy.data.actions.remove(action)
                    counts["actions"] += 1
            if self.remove_sheet and sheet is not None:
                bpy.data.images.remove(sheet)
                counts["images"] += 1
            if self.remove_sprite and sprite is not None:
                bpy.data.images.remove(sprite)
                counts["images"] += 1

        self._targets = None
        self.report({'INFO'}, rpt("Purged: object animations {}, actions {}, images {}, node groups {}").format(
            counts["animations"], counts["actions"], counts["images"], counts["node_groups"]))
        return {'FINISHED'}


    def invoke(self, context, event):
        self._targets = purge_targets(context.edit_image)
        if self._targets.sheet is not None and self._targets.sheet == context.edit_image:
            # The user selected the spritesheet, not the "original" image.
            self.remove_sprite = False
        return context.window_manager.invoke_props_dialog(self)


class SB_OT_sprite_replace(bpy.types.Operator):
    bl_description = "Replace current texture with a file using Aseprite. The update may overwrite the current texture"
    bl_idname = "pribambase.sprite_replace"
    bl_label = "Replace..."
    bl_options = {'UNDO'}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    relative: bpy.props.BoolProperty(name="Relative Path", description="Select the file relative to blend file")

    # dialog settings
    filter_glob: bpy.props.StringProperty(default="*.ase;*.aseprite;*.bmp;*.flc;*.fli;*.gif;*.ico;*.jpeg;*.jpg;*.pcx;*.pcc;*.png;*.tga;*.webp", options={'HIDDEN'})
    use_filter: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return (addon.connected or SB_OT_launch.poll(context)) and \
            context.area.type == 'IMAGE_EDITOR'

    def execute(self, context):
        if not launch_ase():
            return {'CANCELLED'}

        self.__class__._last_relative = self.relative
        img = context.edit_image

        if img.sb_props.is_sheet:
            img = next((i for i in bpy.data.images if i.sb_props.sheet == img), img)

        if img.sb_props.is_layer:
            img = layers.find_tree(img)

        img.sb_props.source_set(self.filepath, self.relative)
        msg = encode.sprite_open(name=self.filepath, flags=img.sb_props.sync_flags)
        addon.server.send(msg)

        return {'FINISHED'}


    def invoke(self, context, event):
        self.invoke_context = context

        # I have a feeling blender already has a solution but can't seem to find it
        if not hasattr(self.__class__, "_last_relative"):
            self.__class__._last_relative = addon.prefs.use_relative_path
        self.relative = self.__class__._last_relative

        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class SB_OT_sprite_make_animated(bpy.types.Operator):
    bl_idname = "pribambase.sprite_make_animated"
    bl_label = "Enable Animation"
    bl_description = ("Mark the image as animated, same as checking Animation in the Aseprite sync popup. Objects still "
                      "need Set Up Animation")
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return (addon.connected or SB_OT_launch.poll(context)) and \
            context.area.type == 'IMAGE_EDITOR' and context.edit_image and \
            'SHEET' not in context.edit_image.sb_props.sync_flags and not context.edit_image.sb_props.is_sheet
    
    def execute(self, context):
        if not launch_ase():
            return {'CANCELLED'}
            
        img = context.edit_image
        img.sb_props.sync_flags = {'SHEET', *img.sb_props.sync_flags}
        msg = encode.sprite_open(img.sb_props.sync_name, img.sb_props.sync_flags)
        addon.server.send(msg)
        return {'FINISHED'}


class SB_OT_sprite_reload_all(bpy.types.Operator):
    bl_idname = "pribambase.sprite_reload_all"
    bl_label = "Reload Sprites"
    bl_description = ("Update data for all sprite textures from their original files. Files on disk may differ from "
                      "unsaved edits")
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return addon.connected or SB_OT_launch.poll(context)

    def execute(self, context):
        if not launch_ase():
            return {'CANCELLED'}
        addon.server.send(encode.peek([it for it in addon.texture_list if path.exists(it[0])]))
        return {'FINISHED'}
