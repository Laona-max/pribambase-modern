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

"""
Connection panel and general stuff.
"""

import bpy

from .addon import addon
from .image import SB_OT_sprite_reload_all, material_images, edit_target
from .setup import SB_OT_launch
from .i18n import CONTEXT, iface


class SB_PT_uv_draw(bpy.types.Panel):
    bl_idname = "SB_PT_uv_draw"
    bl_label = "UV Style"
    bl_category = "Pribambase"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}
        

    def draw(self, ctx):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        watch_row = layout.row()
        watch_row.enabled = addon.prefs.uv_sync_auto
        watch_row.prop(addon.state, "uv_watch")
        size_row = layout.row(align=True)
        if addon.state.uv_is_relative:
            size_row.prop(addon.state, "uv_scale")
            size_row.prop(addon.state, "uv_is_relative", icon='LINKED', text="")
        else:
            size_row.prop(addon.state, "uv_size")
            size_row.prop(addon.state, "uv_is_relative", icon='UNLINKED', text="")
        layout.prop(addon.state, "uv_color")
        layout.prop(addon.state, "uv_weight")


class SB_PT_edit(bpy.types.Panel):
    bl_idname = "SB_PT_edit"
    bl_label = "Edit"
    bl_category = "Pribambase"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"


    def draw(self, context):
        layout = self.layout

        draw_texture_setup(layout, context)
        draw_material_images(layout, context)

        # Legacy plane buttons are intentionally disabled, with code retained.
        # planes = layout.box()
        # planes.label(text="建立圖片平面（新增物件）", icon='MESH_PLANE')
        # planes.label(text="把圖片放在新平面上")
        # op = planes.operator("pribambase.plane_add", text="使用現有貼圖建立平面", icon='FILE_IMAGE')
        # op.new_image = False
        # op.from_file = False
        # op = planes.operator("pribambase.plane_add", text="從檔案建立平面…", icon='FILE_FOLDER')
        # op.new_image = False
        # op.from_file = True
        # op = planes.operator("pribambase.plane_add", text="新建畫布並建立平面…", icon='FILE')
        # op.new_image = True
        # op.from_file = False

        # layout.operator("pribambase.material_add", icon='MATERIAL')
        
        row = layout.row()
        row.operator("pribambase.sprite_reload_all", icon='FILE_REFRESH')
        if not SB_OT_sprite_reload_all.poll(context):
            row.label(text="", icon='UNLINKED')


def draw_texture_setup(layout, context):
    box = layout.box()
    box.label(text='Apply Texture to Object', text_ctxt=CONTEXT, icon='MATERIAL')
    obj = context.active_object
    if obj is None or obj.type != 'MESH' or not obj.select_get():
        box.label(text='Select a mesh object first', text_ctxt=CONTEXT)
    else:
        # Data names are shown as they are, never translated.
        box.label(text=iface('Active object: {}').format(obj.name), translate=False)
        material = obj.active_material.name if obj.active_material else iface('None, one will be created')
        box.label(text=iface('Material: {}').format(material), translate=False)
    row = box.row()
    row.enabled = context.mode == 'OBJECT' or addon.state.texture_add_plane
    row.prop(addon.state, 'texture_add_plane')
    box.prop(addon.state, 'texture_create_material')
    if addon.state.texture_add_plane and context.mode != 'OBJECT':
        box.label(text='Switch to Object Mode to add a plane', text_ctxt=CONTEXT, icon='INFO')
    for source, label, icon in (
            ('EXISTING', 'Use Existing Blender Image...', 'FILE_IMAGE'),
            ('FILE', 'Choose Image File...', 'FILE_FOLDER'),
            ('NEW', 'New Aseprite Canvas...', 'FILE_NEW')):
        op = box.operator('pribambase.texture_apply', text=label, text_ctxt=CONTEXT, icon=icon)
        op.source_type = source
        op.add_plane = addon.state.texture_add_plane
        op.create_material = addon.state.texture_create_material


def draw_material_images(layout, context):
    box = layout.box()
    box.label(text='Material Textures → Aseprite', text_ctxt=CONTEXT, icon='IMAGE_DATA')
    images = material_images(context)
    if not images:
        box.label(text='Select a model with a textured material', text_ctxt=CONTEXT)
        return
    seen = set()
    for image in images:
        try:
            _, name, _, is_layer = edit_target(image)
        except ValueError:
            name, is_layer = image.name, False
        key = name if is_layer else image.as_pointer()
        if key in seen:
            continue
        seen.add(key)
        label = bpy.path.basename(name) if is_layer else image.name
        op = box.operator('pribambase.sprite_edit', text=label, translate=False, icon='GREASEPENCIL')
        op.image_name = image.name


class SB_PT_shader_images(bpy.types.Panel):
    bl_label = 'Open in Aseprite'
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'Pribambase'

    @classmethod
    def poll(cls, context):
        return context.space_data.tree_type == 'ShaderNodeTree'

    def draw(self, context):
        draw_material_images(self.layout, context)


class SB_PT_link(bpy.types.Panel):
    bl_idname = "SB_PT_link"
    bl_label = "Sync"
    bl_category = "Pribambase"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"


    def draw(self, context):
        layout = self.layout
        from .dispatch import updates
        from time import strftime, localtime
        # One status row: the message names the state (incl. Connection failed), the
        # icon shows it at a glance. The version is in the add-on preferences.
        icon = 'UNLINKED'
        if addon.connected:
            icon = 'CHECKMARK'
        elif addon.server_up:
            icon = 'SORTTIME'
        layout.label(text=addon.connection_message, text_ctxt=CONTEXT, icon=icon)
        if updates.pending:
            layout.label(text=iface("Pending updates: {}").format(updates.pending), translate=False)
        if updates.last_success:
            last = strftime('%H:%M:%S', localtime(updates.last_success))
            layout.label(text=iface("Last sync: {}").format(last), translate=False)
        if updates.error:
            box = layout.box()
            box.alert = True
            # Already translated when the error was raised.
            box.label(text=updates.error.strip().splitlines()[-1][:90], icon='ERROR', translate=False)
            box.prop(addon.state, 'sync_error', text='Details', text_ctxt=CONTEXT)
        layout.operator('pribambase.full_sync', text='Full Sync', text_ctxt=CONTEXT, icon='FILE_REFRESH')

        if addon.server_up:
            layout.operator("pribambase.server_stop", text="Stop", text_ctxt=CONTEXT, icon='DECORATE_LIBRARY_OVERRIDE')
        else:
            layout.operator("pribambase.launch", icon='GREASEPENCIL')
            layout.operator("pribambase.server_start", text="Connect", text_ctxt=CONTEXT, icon='DECORATE_LINKED')
        
        if "Arm" in bpy.data.worlds:
            layout.prop(context.scene.sb_state, "use_sync_armory")
            

class SB_MT_sprite(bpy.types.Menu):
    bl_label = "Sprite"
    bl_idname = "SB_MT_sprite"


    def draw(self, context):
        layout = self.layout
        connected = addon.connected
        active = connected or SB_OT_launch.poll(context)

        layout.operator("pribambase.sprite_new", icon='FILE_NEW' if active else 'UNLINKED')
        layout.operator("pribambase.sprite_open", icon='FILE_FOLDER' if active else 'UNLINKED')
        layout.operator("pribambase.sprite_edit", icon='GREASEPENCIL' if active else 'UNLINKED')
        layout.operator("pribambase.sprite_edit_copy", icon='DUPLICATE' if active else 'UNLINKED')
        layout.operator("pribambase.sprite_replace", icon='FILE_REFRESH' if active else 'UNLINKED')
        layout.separator()
        layout.operator("pribambase.sprite_make_animated")
        layout.operator("pribambase.uv_send_ui", icon='UV_VERTEXSEL' if connected else 'UNLINKED')


    def header_draw(self, context):
        # deceiptively, self is not the menu here but the header
        self.layout.menu("SB_MT_sprite")
        if context.area.ui_type == 'UV':
            self.layout.operator("pribambase.uv_image_match", icon='IMAGE_DATA')


class SB_PT_sprite(bpy.types.Panel):
    bl_idname = "SB_PT_sprite"
    bl_label = "Sprite Info"
    bl_category = "Pribambase"
    bl_space_type = "IMAGE_EDITOR"
    bl_region_type = "UI"


    def draw(self, context):
        layout = self.layout

        if not context.edit_image:
            layout.label(text="No image", text_ctxt=CONTEXT, icon='INFO')
            return
            
        img = context.edit_image
        props = img.sb_props
        origin = next((i for i in bpy.data.images if i.sb_props.sheet == img), None)

        sprite = layout.row(align=True)
        source = sprite.row()
        if props.is_sheet and origin:
            source.prop(origin.sb_props, "source")
            
            sub = layout.row()
            sub.alignment = 'RIGHT'
            sub.label(text=iface("Sheet {} × {}, {} frames").format(props.sheet_size[0], props.sheet_size[1], props.animation_length), translate=False)

        else:
            source.prop(context.edit_image.sb_props, "source")
            row = layout.row()
            row.enabled = False
            row.prop(context.edit_image.sb_props, "sheet")

        sprite.operator("pribambase.sprite_purge", icon='TRASH', text="")


class SB_PT_sprite_edit(bpy.types.Panel):
    bl_idname = "SB_PT_sprite_edit"
    bl_label = "Edit"
    bl_category = "Pribambase"
    bl_space_type = "IMAGE_EDITOR"
    bl_region_type = "UI"


    def draw(self, context):
        layout = self.layout
        connected = addon.connected

        if not connected:
            layout.operator("pribambase.server_start", icon='ERROR')
            layout.separator()

        if not context.edit_image:
            layout.label(text="No image", text_ctxt=CONTEXT, icon='INFO')
            return

        SB_MT_sprite.draw(self, layout)


class SB_PT_animation(bpy.types.Panel):
    bl_idname = "SB_PT_animation"
    bl_label = "Animation"
    bl_category = "Pribambase"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"


    def draw(self, context):        
        layout = self.layout

        if context.active_object and context.active_object.type == 'MESH':
            obj = context.active_object
            
            # Info
            if next((False for img in bpy.data.images if img.sb_props.sheet), True):
                layout.row().label(text="No synced animations", text_ctxt=CONTEXT, icon='INFO')

            if not obj.material_slots:
                layout.row().label(text="No material", text_ctxt=CONTEXT, icon='INFO')

            if obj.sb_props.animation:
                layout.row().label(text=obj.sb_props.animation.name, icon='IMAGE_DATA', translate=False)

                try:
                    drivers = obj.modifiers["UV Frame (Pribambase)"].object_to.animation_data.drivers
                    if not next((True for d in drivers if d.data_path == "location")):
                        layout.row().label(text="Driver curve not found", text_ctxt=CONTEXT, icon='ERROR')
                except KeyError:
                    layout.row().label(text="UVWarp not found", text_ctxt=CONTEXT, icon='ERROR')
                except AttributeError:
                    layout.row().label(text="Driver not found", text_ctxt=CONTEXT, icon='ERROR')

                if "pribambase_frame" not in obj:
                    layout.row().label(text="Property not found", text_ctxt=CONTEXT, icon='ERROR')
            else:
                layout.label(text="No animation set up", text_ctxt=CONTEXT, icon='IMAGE_DATA')
                layout.operator("pribambase.spritesheet_rig", icon='ADD', text="Animate", text_ctxt=CONTEXT)

            row = layout.row()
            row.enabled = bool("pribambase_frame" in obj and obj.sb_props.animation)
            if "pribambase_frame" in obj:
                row.prop(obj, '["pribambase_frame"]', text="Frame", text_ctxt=CONTEXT)
            else:
                row.prop(addon.state, "frame_stub", text="Frame", text_ctxt=CONTEXT)

            row = layout.row(align=True)
            row.enabled = bool(obj.animation_data)

            sub = row.column()
            sub.enabled = bool(obj.sb_props.animation)
            sub.prop(obj.sb_props, "animation_tag_setter", text="Tag", text_ctxt=CONTEXT)
            
            if addon.state.action_preview_enabled:
                active_picked = (context.active_object == addon.state.action_preview)
                row.operator("pribambase.action_preview_set", icon='EYEDROPPER', text="", depress=active_picked)
                row.operator("pribambase.action_preview_clear", icon='PREVIEW_RANGE', text="", depress=True)
            else:
                row.operator("pribambase.action_preview_set", icon='PREVIEW_RANGE', text="")

            if obj.sb_props.animation:
                layout.row().operator("pribambase.spritesheet_unrig", icon='TRASH')

        else:
            layout.label(text="Select a mesh", text_ctxt=CONTEXT)
