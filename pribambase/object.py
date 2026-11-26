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
Working with objects (mesh, material, sprites, ...)
"""

import bpy
from bpy_extras import object_utils
from os import path

from .addon import addon
from .compat import action_curves, socket
from .image import COLOR_MODES
from . import util
from . import modify
from . import ase
from .i18n import rpt, tip


_sprite_enum_items_ref = None

def _get_sprite_enum_items(self, context):
    # enum items reference must be stored to avoid crashing the UI
    global _sprite_enum_items_ref

    if context:
        images = (("IMG" + img.name, img.name, "") for img in bpy.data.images if not img.sb_props.is_layer and not img.sb_props.is_sheet and img.source in ('FILE', 'GENERATED'))
        trees = (("GRP" + tree.name, tree.name, "") for tree in bpy.data.node_groups if tree.type == 'SHADER' and tree.sb_props.source)
        _sprite_enum_items_ref = [*images, *trees] 
    else:
        _sprite_enum_items_ref = []
        
    return _sprite_enum_items_ref


_anim_sprite_enum_items_ref = None

def _get_anim_sprite_enum_items(self, context):
    # enum items reference must be stored to avoid crashing the UI
    global _anim_sprite_enum_items_ref
    _sprite_enum_items_ref = [(img.name, img.name, "") for img in bpy.data.images if img.sb_props.sheet] if context else []
    return _sprite_enum_items_ref


# The legacy material and plane tools below (SB_OT_material_add, SB_OT_plane_add) are disabled and not
# registered, so their text is not translated. Move it to i18n.py before enabling them again.

# Pretty annoying but Add SPrite operator should incorporate material creation/assignment, so goo portion of material setup will live outside the operator
_material_sprite_common_props = {    
    "two_sided": bpy.props.BoolProperty(
        name="雙面顯示",
        description="讓每個面的正面與背面都可見",
        default=False),
    
    "sheet": bpy.props.BoolProperty(
        name="動畫同步",
        description="材質使用精靈圖集影像；適用於已設定或準備設定 UV 動畫的物件",
        default=False),

    "blend": bpy.props.EnumProperty(name="混合模式", description="設定材質模擬的混合方式", items=(
        ('NORM', "一般", "", 0),
        ('ADD', "相加", "", 1),
        ('MUL', "色彩增值", "", 2)), 
        default='NORM'),
        
    "sprite": bpy.props.EnumProperty(
        name="精靈圖",
        description="要使用的影像或分層節點群組",
        items=_get_sprite_enum_items)}


def _draw_material_props(self:bpy.types.Operator, layout:bpy.types.UILayout):
    if self.sprite[:3] == 'IMG' and bpy.data.images[self.sprite[3:]].sb_props.sheet:
        layout.prop(self, "sheet")
    layout.prop(self, "two_sided")
    layout.prop(self, "blend")


class SB_OT_material_add(bpy.types.Operator):
    bl_idname = "pribambase.material_add"
    bl_label = "新增像素材質"
    bl_description = "快速建立像素材質，使用最接近取樣以保留清晰的像素邊緣"
    bl_options = {'REGISTER', 'UNDO'}

    shading: bpy.props.EnumProperty(name="明暗處理", description="材質的受光方式",
        items=(
            ('LIT', "受光", "會受到場景燈光影響的基本材質", 1), 
            ('SHADELESS', "不受光", "以自發光顯示貼圖，場景沒有燈光也能看見", 2)), 
        default='LIT')
    
    assign: bpy.props.BoolProperty(name="指定給選取物件",
        description="將新材質指定給選取的物件；關閉時只建立材質", 
        default=True)

    sheet: _material_sprite_common_props["sheet"]
    two_sided: _material_sprite_common_props["two_sided"]
    blend: _material_sprite_common_props["blend"]
    sprite: _material_sprite_common_props["sprite"]


    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True

        sprow = layout.row()
        sprow.prop(self, "sprite")
        if not self.sprite:
            sprow.label(text="必須指定", icon='ERROR')
        layout.row().prop(self, "shading", expand=True)
        _draw_material_props(self, layout)
        layout.row().prop(self, "assign")


    @classmethod
    def poll(cls, context):
        return next((True for i in bpy.data.images if not i.sb_props.is_sheet), False)
    

    def execute(self, context):
        if not self.sprite:
            self.report({'ERROR'}, "請先指定精靈圖影像；尚未建立材質。")
            return {'CANCELLED'}
        img_type, img_name = self.sprite[:3], self.sprite[3:]

        mat = bpy.data.materials.new(img_name)
        # create nodes
        mat.use_nodes = True
        mat.use_backface_culling = not self.two_sided
        methods = {item.identifier for item in mat.bl_rna.properties['surface_render_method'].enum_items}
        mat.surface_render_method = 'DITHERED' if 'DITHERED' in methods else next(iter(methods))
        
        tree = mat.node_tree
        
        if img_type == 'IMG':
            img = bpy.data.images[img_name]

            if img.sb_props.sheet and self.sheet:
                img = img.sb_props.sheet

            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = img
            tex.interpolation = 'Closest'
            tex.extension = 'CLIP'

        elif img_type == 'GRP':
            img = bpy.data.node_groups[img_name]
            tex = tree.nodes.new('ShaderNodeGroup')
            tex.node_tree = img

        else:
            raise RuntimeError()
            
        tex.location = (-500, 100)

        bsdf = next((n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED'))
        bsdf.location = (-200, 250)
        try: # probably fails in older blender versions
            bsdf.inputs[0].default_value = (0, 0, 0) # Base Color
        except: # definitely fails in newer blender versions 
            bsdf.inputs[0].default_value = (0, 0, 0, 1) # Base Color

        if self.shading == 'LIT':
            tree.links.new(tex.outputs[0], bsdf.inputs[0]) # Color : Base Color
        elif self.shading == 'SHADELESS':
            socket(bsdf, 'Base Color').default_value = (0, 0, 0, 1)
            socket(bsdf, 'Specular IOR Level').default_value = 0
            socket(bsdf, 'Emission Strength').default_value = 1
            tree.links.new(tex.outputs[0], socket(bsdf, 'Emission Color'))
        tree.links.new(tex.outputs[1], socket(bsdf, 'Alpha')) # : Alpha

        out = next((n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL'))
        out.location = (300, 50)

        if self.blend == 'ADD':
            if 'BLENDED' in methods:
                mat.surface_render_method = 'BLENDED'
            trans = tree.nodes.new("ShaderNodeBsdfTransparent")
            trans.location = (80, 100)
            add = tree.nodes.new("ShaderNodeAddShader")
            add.location = (130, -100)
            tree.links.new(trans.outputs[0], add.inputs[0]) # BSDF
            tree.links.new(bsdf.outputs[0], add.inputs[1]) # BSDF
            tree.links.new(add.outputs[0], out.inputs[0]) # Shader : Surface

        elif self.blend == 'MUL':
            if 'BLENDED' in methods:
                mat.surface_render_method = 'BLENDED'
            tree.nodes.remove(bsdf)
            trans = tree.nodes.new("ShaderNodeBsdfTransparent")
            trans.location = (0, -20)
            tree.links.new(tex.outputs[0], trans.inputs[0]) # Color : Color
            tree.links.new(trans.outputs[0], out.inputs[0]) # BSDF : Surface

        if self.assign:
            for obj in context.selected_objects:
                obj.active_material = mat

        return {'FINISHED'}


    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


class SB_OT_plane_add(bpy.types.Operator):
    bl_idname = "pribambase.plane_add"
    bl_label = "建立圖片平面"
    bl_description = "在物件模式建立獨立的 2D 精靈圖平面，並設定尺寸、朝向、原點與材質"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        if properties.new_image:
            return "新建 Aseprite 畫布，並在 Blender 建立使用它的獨立平面物件；可設定平面尺寸、朝向、原點與材質"
        if properties.from_file:
            return "選取圖片或 Aseprite 原稿，並在 Blender 建立使用它的獨立平面物件；可設定平面尺寸、朝向、原點與材質"
        return "選擇 Blender 已有的貼圖，並建立使用它的獨立平面物件；適合 2D 角色、招牌或背景片"

    scale: bpy.props.FloatProperty(
        name="貼圖像素密度", 
        description="每個世界單位的像素數；預設讓一個世界格線間距對應一個像素")

    pivot: bpy.props.FloatVectorProperty(
        name="原點位置",
        description="原點在貼圖中的位置；例如相對座標 (0, 0) 為左下角，(0.5, 0) 為下緣中央",
        size=2,
        subtype='XYZ',
        default=(0.5,0.5))
    
    pivot_relative: bpy.props.BoolProperty(
        name="使用相對原點座標",
        description="開啟時將原點位置視為 0 到 1 的 UV 相對座標；關閉時使用像素座標",
        default=True)
    
    facing: bpy.props.EnumProperty(
        name="朝向",
        description="精靈圖平面的正面朝向；例如選擇頂面，便可從頂視圖看見正面",
        items=(
            ('YNEG', "前方", "朝向 Y 軸負向"),
            ('YPOS', "後方", "朝向 Y 軸正向"),
            ('XNEG', "左方", "朝向 X 軸負向"),
            ('XPOS', "右方", "朝向 X 軸正向"),
            ('ZPOS', "頂面", "朝向 Z 軸正向"),
            ('ZNEG', "底面", "朝向 Z 軸負向"),
            ('SPH', "面向目標", "從任何角度朝向指定物件，通常為攝影機（球形看板）"),
            ('CYL', "水平面向目標", "只繞 Z 軸旋轉以朝向指定物件，保持直立（圓柱看板）")),
        default='YNEG')

    look_at: bpy.props.EnumProperty(
        name="朝向目標",
        description="看板平面要朝向的物件",
        items=(
            ('CAMERA', "作用中攝影機", "場景目前使用的攝影機"),
            ('ACTIVE', "作用中物件", "目前的作用中物件"),
            ('NONE', "不指定", "暫不指定朝向目標")),
        default='CAMERA'
    )

    shading: bpy.props.EnumProperty(name="明暗處理", description="材質的受光方式",
        items=(
            ('NONE', "不建立", "只建立平面，不建立材質", 0),
            ('LIT', "受光", "會受到場景燈光影響的基本材質", 1), 
            ('SHADELESS', "不受光", "以自發光顯示貼圖，場景沒有燈光也能看見", 2)), 
        default='LIT')
    
    layers: bpy.props.BoolProperty(
        options={'HIDDEN'},
        name="分層同步", 
        description="將各圖層分開同步至 Blender，再用節點群組合成；關閉時只同步合併後的單張影像。與 Aseprite 同步視窗的分層同步選項相同",
        default=False)
    
    ## New Image
    new_image: bpy.props.BoolProperty(name="新建影像", options={'HIDDEN'})

    new_sprite: bpy.props.StringProperty(
        name="名稱",
        description="貼圖名稱；在 Aseprite 儲存檔案前，也會顯示在文件分頁上",
        default="Sprite")

    new_size: bpy.props.IntVectorProperty(
        name="尺寸",
        description="新畫布的寬度與高度，單位為像素",
        default=(128, 128),
        size=2,
        min=1,
        max=65535)

    new_mode: bpy.props.EnumProperty(
        name="色彩模式",
        description="新精靈圖使用的色彩模式",
        items=COLOR_MODES,
        default='rgba')
    
    ## FILE DIALOG
    from_file: bpy.props.BoolProperty(name="開啟檔案", options={'HIDDEN'})
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    relative: bpy.props.BoolProperty(name="相對路徑", description="將檔案位置儲存為相對於 .blend 檔案的路徑")
    # dialog settings
    filter_glob: bpy.props.StringProperty(default="*.ase;*.aseprite;*.bmp;*.jpeg;*.jpg;*.png", options={'HIDDEN'})
    use_filter: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

    ## MATERIAL PROPS
    sheet: _material_sprite_common_props["sheet"]
    two_sided: _material_sprite_common_props["two_sided"]
    blend: _material_sprite_common_props["blend"]
    sprite: _material_sprite_common_props["sprite"]

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.label(text="確認後會新增獨立平面物件", icon='INFO')
        if self.from_file:
            layout.label(text="從檔案建立平面")
        
        if self.new_image:
            layout.prop(self, "new_sprite")
            layout.prop(self, "new_size")
            layout.prop(self, "new_mode")
            layout.prop(self, "sheet")
        elif self.from_file:
            layout.label(text="精靈圖：")
            layout.prop(self, "sheet")
        else:
            layout.row().prop(self, "sprite")

        layout.label(text="平面")
        layout.prop(self, "facing")
        if self.facing in ('SPH', 'CYL'):
            row = layout.row()
            row.prop(self, "look_at")
        layout.prop(self, "scale")
        layout.prop(self, "pivot")
        layout.prop(self, "pivot_relative", text="相對座標")
        
        layout.label(text="材質")
        layout.row().prop(self, "shading", expand=True)
        if self.shading != 'NONE':
            _draw_material_props(self, layout)


    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT':
            cls.poll_message_set("新增獨立精靈圖平面需要物件模式，請先按 Tab 離開編輯模式")
            return False
        return next((True for i in bpy.data.images if not i.sb_props.is_sheet), False)
    

    def execute(self, context):
        # Reject before opening/syncing images or creating any geometry.
        if context.mode != 'OBJECT':
            self.report({'ERROR'}, "請先切換到物件模式，再新增獨立精靈圖平面")
            return {'CANCELLED'}
        look_at_object = context.active_object

        if self.new_image:
            bpy.ops.pribambase.sprite_new(
                sprite=self.new_sprite, 
                size=self.new_size, 
                mode=self.new_mode, 
                sheet=self.sheet)
            w,h = self.new_size
            img = bpy.data.images[self.new_sprite]
            self.sprite = 'IMG' + self.new_sprite

        elif self.from_file:
            if self.filepath.endswith(".ase") or self.filepath.endswith(".aseprite"):
                (w, h), _ = ase.info(self.filepath)
                img_name = path.basename(self.filepath)

                if addon.connected:
                    # open the sprite normally
                    res = bpy.ops.pribambase.sprite_open(filepath=self.filepath, relative=self.relative, sheet=self.sheet, layers=self.layers)
                    if 'CANCELLED' in res:
                        return res
                else:
                    # make a stub and wait for the user to launch Ase
                    bpy.ops.pribambase.sprite_stub(name=img_name, source=self.filepath, layers=self.layers, sheet=self.sheet)
                    self.report({'INFO'}, "已建立佔位影像。請連線 Aseprite 並開啟來源檔案，以取得實際影像內容。")

                if self.layers:
                    img = next(g for g in bpy.data.node_groups if g.type == 'SHADER' and g.sb_props.source_abs == self.filepath)
                    self.sprite = 'GRP' + img.name
                else:
                    img = next(i for i in bpy.data.images if i.sb_props.source_abs == self.filepath)
                    self.sprite = 'IMG' + img.name
            else:
                # blender supported
                img = bpy.data.images.load(self.filepath)
                w, h = img.size
                self.sprite = 'IMG' + img.name
            
        else:
            img_type, img_name = self.sprite[:3], self.sprite[3:]

            if img_type == 'IMG':
                img = bpy.data.images[img_name]
                w,h = img.size
            elif img_type == 'GRP':
                img = bpy.data.node_groups[img_name]
                w,h = img.sb_props.size

        # normalize to pixel coord
        px, py = self.pivot
        if self.pivot_relative:
            px *= w
            py *= h
        px = w - px

        # start with 2d uv coords, scaled to pixels
        points = []
        for u,v in [(w - px, -py), (-px, -py), (-px, h - py), (w - px, h - py)]:
            # scale to grid, flip if needed
            f = -1 if self.facing in ('XPOS', 'YNEG', 'ZPOS', 'SPH', 'CYL') else 1
            u = u * f / self.scale
            v = v / self.scale
            # now add third coord
            if self.facing in ('XPOS', 'XNEG'):
                points.append((0, u, v))
            elif self.facing in ('YPOS', 'YNEG'):
                points.append((u, 0, v))
            elif self.facing in ('ZPOS', 'SPH', 'CYL'):
                points.append((u, v, 0))
            elif self.facing == 'ZNEG':
                points.append((-u, -v, 0))

        mesh = bpy.data.meshes.new("Plane")
        mesh.from_pydata(
            vertices=points,
            edges=[(0, 1),(1, 2),(2, 3),(3, 0)],
            faces=[(0, 1, 2, 3)])
        mesh.uv_layers.new().data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])

        # object_data_add joins into an active edit mesh and can also honor
        # the global 'Enter Edit Mode' preference. This operation needs a
        # separate object in Object Mode for material and animation setup.
        obj = bpy.data.objects.new("Sprite", mesh)
        layer_collection = context.layer_collection or context.view_layer.active_layer_collection
        layer_collection.collection.objects.link(obj)
        obj.matrix_world = object_utils.add_object_align_init(context, None)
        space = context.space_data
        if space and space.type == 'VIEW_3D' and space.local_view:
            obj.local_view_set(space, True)
        for selected in context.selected_objects:
            selected.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        if self.shading != 'NONE':
            bpy.ops.pribambase.material_add(shading=self.shading, two_sided=self.two_sided, sheet=self.sheet, blend=self.blend, sprite=self.sprite)
        
        if isinstance(img, bpy.types.Image) and img.sb_props.sheet:
            bpy.ops.pribambase.spritesheet_rig(sprite=img.name)

        # TODO remove this
        if self.facing in ('SPH', 'CYL'):
            # Face camera
            face:bpy.types.CopyRotationConstraint = obj.constraints.new('COPY_ROTATION')
            if self.facing == 'CYL':
                face.use_x = False
                face.use_y = False

            if self.look_at == 'CAMERA':
                face.target = context.scene.camera
            elif self.look_at == 'ACTIVE':
                face.target = look_at_object

            if self.facing == 'CYL':
                # For cylindric, also constrain rotation
                lock = obj.constraints.new('LIMIT_ROTATION')
                lock.use_limit_x = True
                lock.use_limit_y = True

        return {'FINISHED'}


    def invoke(self, context, event):
        self.scale = 1 / context.space_data.overlay.grid_scale

        if self.from_file:
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        else:
            title = "新建畫布並建立平面" if self.new_image else "使用現有貼圖建立平面"
            return context.window_manager.invoke_props_dialog(self, title=title, confirm_text="建立平面")


_uv_map_enum_items_ref = None
def _uv_map_enum_items(self, context):
    # enum items reference must be stored to avoid crashing the UI
    global _uv_map_enum_items_ref
    if context is None:
        _uv_map_enum_items_ref = []
    else: 
        _uv_map_enum_items_ref = [("__none__", "", "", 0)] + [(layer.name, layer.name, "", i + 1) for i,layer in enumerate(context.active_object.data.uv_layers)]
    return _uv_map_enum_items_ref
    
class SB_OT_spritesheet_rig(bpy.types.Operator):
    bl_idname = "pribambase.spritesheet_rig"
    bl_label = "Set Up Animation"
    bl_description = "Set up spritesheet UV animation for this object. Does not assign materials or textures"
    bl_options = {'UNDO'}

    uv_map: bpy.props.EnumProperty(
        name="UV Layer",
        description="UV layer that transforms apply to",
        items=_uv_map_enum_items)
    
    update_nodes: bpy.props.BoolProperty(
        name="Update Image Nodes",
        description=("Replace the image with the spritesheet in Image Texture nodes of the object's active material. "
                     "A shared material is copied first"),
        default=True)

    sprite: bpy.props.EnumProperty(
        name="Sprite",
        description="Sprite to use. Only sprites with animation sync are available",
        items=_get_anim_sprite_enum_items)


    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "sprite")
        layout.prop(self, "uv_map")
        layout.prop(self, "update_nodes")
    

    @classmethod
    def poll(self, context):
        # need a mesh to store modifiers these days
        return context.active_object and context.active_object.type == 'MESH' and context.active_object.select_get() \
                and next((img for img in bpy.data.images if img.sb_props.sheet), False) and not context.active_object.sb_props.animation


    def execute(self, context):
        obj:bpy.types.Object = context.active_object
        img:bpy.types.Image = bpy.data.images[self.sprite]
        if not img:
            self.report({'ERROR'}, rpt("No sprite selected"))
            return {'CANCELLED'}
        start = img.sb_props.sheet.sb_props.sheet_start

        prop_path = '["pribambase_frame"]'
        obj.sb_props.animation = img

        # create animation_data. Not having one breaks action setter shortcut
        if obj.animation_data is None:
            obj.animation_data_create()

        # custom property
        if "pribambase_frame" not in obj:
            obj["pribambase_frame"] = start
            # The description is stored in the .blend: write it once, in the tooltip
            # language of that moment, and leave an existing description alone.
            description = tip("Animation frame, uses the same numbering as timeline in Aseprite")
            try:
                # 3.0
                obj.id_properties_ui("pribambase_frame").update(description=description)
            except AttributeError:
                # 2.[8/9]x
                if "_RNA_UI" not in obj:
                    obj["_RNA_UI"] = {}
                obj["_RNA_UI"]["pribambase_frame"] = { "description": description}

        # modifier
        if "UV Frame (Pribambase)" not in obj.modifiers:
            obj.modifiers.new("UV Frame (Pribambase)", "UV_WARP")
        
        uvwarp:bpy.types.UVWarpModifier = obj.modifiers["UV Frame (Pribambase)"]
        uvwarp.uv_layer = "" if self.uv_map == "__none__" else self.uv_map
        uvwarp.center = (0.0, 1.0)

        if not uvwarp.object_from:
            uvwarp.object_from = addon.uv_offset_origin
        
        if not uvwarp.object_to:
            uvwarp.object_to = bpy.data.objects.new("~PribambaseUVDriver_" + obj.name, None)
            uvwarp.object_to.use_fake_user = True
            uvwarp.object_to.parent = uvwarp.object_from
        offset = uvwarp.object_to

        modify.sheet_animation(obj, obj.sb_props.animation)

        # revive the curves if needed
        if offset.animation_data and offset.animation_data.action:
            for fcurve in action_curves(offset.animation_data.action):
                if fcurve.data_path == prop_path:
                    # It seems there's no way to clear FCURVE_DISABLED flag directly from script
                    # Seems that changing the path does that as a side effect
                    fcurve.data_path += ""
                    fcurve.update()

        offset.animation_data.drivers.update()
        offset.update_tag()

        # try updating the material
        if self.update_nodes and obj.active_material and obj.active_material.use_nodes:
            if obj.active_material.users > 1:
                # duplicate the mat so it doesn't break the rest of the objects using it
                mat_name = obj.active_material.name + " *Sheet*"
                if mat_name not in bpy.data.materials:
                    mat = obj.active_material.copy()
                    mat.name = mat_name
                obj.active_material = bpy.data.materials[mat_name]

            for node in obj.active_material.node_tree.nodes:
                if node.bl_idname == 'ShaderNodeTexImage' and node.image == img:
                    node.image = img.sb_props.sheet

        util.refresh()

        return {'FINISHED'}


    def invoke(self, context, event):
        if not next((True for img in bpy.data.images if img.sb_props.sheet), False):
            self.report({'ERROR'}, rpt("No animated sprites in the current blendfile"))
            return {'CANCELLED'}

        if not context.active_object.data.uv_layers:
            self.report({'ERROR'}, rpt("The object must have at least one UV map"))
            return {'CANCELLED'}
        
        return context.window_manager.invoke_props_dialog(self)


class SB_OT_spritesheet_unrig(bpy.types.Operator):
    bl_idname = "pribambase.spritesheet_unrig"
    bl_label = "Remove Animation"
    bl_description = "Remove modifier, drivers, and custom property created by spritesheet UV animation"
    bl_options = {'UNDO'}

    @classmethod 
    def poll(self, context):
        try:
            return context.active_object.select_get() and context.active_object.sb_props.animation
        except (AttributeError, IndexError):
            return False
    
    def execute(self, context):
        modify.remove_sprite_animation(context.active_object)
        return {'FINISHED'}
