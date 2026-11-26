"""Selected-object texture setup, separate from the disabled legacy plane tool."""
from dataclasses import dataclass

import bpy

from .addon import addon
from .image import COLOR_MODES
from .texture_materials import plan_material
from .texture_sources import prepare_source
from . import util
from .i18n import CONTEXT, iface, tip, rpt, data


_TITLES = {
    'EXISTING': 'Use Existing Blender Image',
    'FILE': 'Choose Image File',
    'NEW': 'New Aseprite Canvas',
}


@dataclass
class _Assignment:
    obj: object
    index: int
    active_index: int
    old_link: str = ''
    old_material: object = None
    appended: bool = False
    old_mesh: object = None
    copied_mesh: object = None
    unchanged: bool = False

    def restore(self):
        if self.unchanged:
            return
        if self.old_mesh is not None:
            if self.appended and self.index < len(self.obj.material_slots):
                self.obj.material_slots[self.index].material = None
            self.obj.data = self.old_mesh
            if (self.copied_mesh is not None and
                    self.copied_mesh.users <= int(self.copied_mesh.use_fake_user)):
                bpy.data.meshes.remove(self.copied_mesh)
        elif self.appended:
            self.obj.material_slots[self.index].material = None
            self.obj.data.materials.pop(index=self.index)
        else:
            slot = self.obj.material_slots[self.index]
            # DATA was never edited: restore the object override and switch
            # back, rather than assigning into another object's shared mesh.
            slot.material = self.old_material
            slot.link = self.old_link
        self.obj.active_material_index = self.active_index


def _assign_material(obj, material):
    index = obj.active_material_index
    receipt = _Assignment(obj, index, index)
    try:
        if index < len(obj.material_slots):
            slot = obj.material_slots[index]
            if slot.material == material:
                receipt.unchanged = True
                return receipt
            receipt.old_link = slot.link
            receipt.old_material = slot.material
            # Keep the material change local even with a shared mesh.
            slot.link = 'OBJECT'
            slot.material = material
        else:
            if obj.data.users > 1 or obj.data.library:
                receipt.old_mesh = obj.data
                receipt.copied_mesh = obj.data.copy()
                obj.data = receipt.copied_mesh
            receipt.index = len(obj.data.materials)
            obj.data.materials.append(material)
            receipt.appended = True
            obj.active_material_index = receipt.index
            obj.material_slots[receipt.index].link = 'OBJECT'
            obj.material_slots[receipt.index].material = material
        return receipt
    except Exception:
        # A failed append can precede creation of a slot.
        if receipt.old_mesh is not None:
            receipt.restore()
        elif receipt.appended:
            receipt.restore()
        elif receipt.old_link:
            receipt.restore()
        raise


def _remove_new_plane(obj, mesh):
    if obj is not None:
        bpy.data.objects.remove(obj, do_unlink=True)
    if mesh is not None and not mesh.users:
        bpy.data.meshes.remove(mesh)


def _rollback_material(edit):
    if not edit.rollback():
        raise RuntimeError(rpt('The material created this time is still in use, so it was kept instead of being deleted'))


def _make_plane(context, image, canvas_size, width):
    """Create a separate front-facing plane, without changing edit modes."""
    height = width * canvas_size[1] / canvas_size[0]
    # Named once, in the language of new data (Blender's "New Data" translation toggle).
    name = image.name + ' ' + data('Plane')
    mesh = bpy.data.meshes.new(name)
    obj = None
    try:
        mesh.from_pydata(
            [(-width / 2, 0, -height / 2), (width / 2, 0, -height / 2),
             (width / 2, 0, height / 2), (-width / 2, 0, height / 2)],
            [], [(0, 1, 2, 3)])
        mesh.uv_layers.new().data.foreach_set('uv', [0, 0, 1, 0, 1, 1, 0, 1])
        obj = bpy.data.objects.new(name, mesh)
        collection = context.layer_collection or context.view_layer.active_layer_collection
        collection.collection.objects.link(obj)
        obj.location = context.scene.cursor.location
        space = context.space_data
        if space and space.type == 'VIEW_3D' and space.local_view:
            obj.local_view_set(space, True)
        return obj, mesh
    except Exception:
        _remove_new_plane(obj, mesh)
        raise


class SB_OT_texture_apply(bpy.types.Operator):
    bl_idname = 'pribambase.texture_apply'
    bl_label = 'Apply Texture to Object'
    bl_description = ('Connect an image to the material in the active object\'s current material slot. Can instead apply '
                      'it only to a new plane, or create a new material')
    bl_options = {'UNDO'}

    source_type: bpy.props.EnumProperty(
        items=(('EXISTING', 'Existing Blender Image', ''),
               ('FILE', 'Image File', ''), ('NEW', 'New Canvas in Aseprite', '')),
        options={'HIDDEN', 'SKIP_SAVE'})
    image_name: bpy.props.StringProperty(name='Image')
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(
        default='*.ase;*.aseprite;*.png;*.jpg;*.jpeg;*.bmp;*.tga;*.webp;*.gif;*.tif;*.tiff',
        options={'HIDDEN'})
    use_filter: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    canvas_name: bpy.props.StringProperty(name='Canvas Name', default='Texture')
    canvas_size: bpy.props.IntVectorProperty(
        name='Canvas Size', description='Width and height of the new Aseprite canvas, in pixels',
        default=(128, 128), size=2, min=1, max=65535)
    color_mode: bpy.props.EnumProperty(
        name='Color Mode', items=COLOR_MODES, default='rgba')
    relative: bpy.props.BoolProperty(name='Relative Path', default=True)
    add_plane: bpy.props.BoolProperty(
        name='Add Plane', default=False,
        description=('Create a separate plane and apply the texture only to it. The original object\'s texture and '
                     'geometry stay unchanged'))
    create_material: bpy.props.BoolProperty(
        name='New Material', default=False,
        description=('Use a new basic material. When off, the current material is kept (copied if it is shared), or one '
                     'is created if there is none'))
    plane_width: bpy.props.FloatProperty(
        name='Plane Width', default=2.0, min=0.001, subtype='DISTANCE',
        description=('Width of the new plane. The height follows the image proportions; the plane is placed at the 3D '
                     'cursor, facing the Front view'))
    target_name: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    file_session: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.source_type == 'NEW':
            return tip("Create a new Aseprite canvas and connect its image to Base Color and Alpha of the active object's material")
        if properties.source_type == 'FILE':
            return tip("Choose an image file or Aseprite source file and connect it to Base Color and Alpha of the active "
                       "object's material")
        return tip("Choose an image already in Blender and connect it to Base Color and Alpha of the active object's material")

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH' or not obj.select_get():
            cls.poll_message_set(tip('Select the mesh object that should use the texture first'))
            return False
        if context.mode not in {'OBJECT', 'EDIT_MESH'}:
            cls.poll_message_set(tip('Switch to Object Mode or mesh Edit Mode'))
            return False
        return True

    def _target(self, context):
        if self.file_session and self.file_session != addon.state.identifier:
            raise ValueError(rpt('A different Blender file is open now. Start Apply Texture again'))
        obj = getattr(self, '_target_ref', None)
        if obj is not None:
            try:
                if bpy.data.objects.get(obj.name) != obj:
                    raise ValueError(rpt('The originally selected object no longer exists. Select it again'))
            except ReferenceError:
                raise ValueError(rpt('The originally selected object no longer exists. Select it again')) from None
        else:
            obj = bpy.data.objects.get(self.target_name) if self.target_name else context.active_object
        if obj is None or obj.type != 'MESH' or context.view_layer.objects.get(obj.name) != obj:
            raise ValueError(rpt('The originally selected mesh object is not in the current view layer. Select it again'))
        return obj

    def _preflight(self, context):
        obj = self._target(context)
        if context.mode not in {'OBJECT', 'EDIT_MESH'}:
            raise ValueError(rpt('Switch to Object Mode or mesh Edit Mode'))
        if self.add_plane and context.mode != 'OBJECT':
            raise ValueError(rpt('Adding a separate plane needs Object Mode. Press Tab to leave Edit Mode first'))
        if not self.add_plane and (obj.library or not obj.is_editable):
            raise ValueError(rpt('This object cannot be edited directly. Make an editable local object first'))
        if not self.add_plane and not len(obj.material_slots) and obj.data.is_editmode and obj.data.users > 1:
            raise ValueError(rpt('This mesh is shared by several objects. Switch to Object Mode first so that a separate material slot can be created'))
        material = obj.active_material
        plan = plan_material(
            material, create_new=self.create_material, new_plane=self.add_plane,
            force_copy=not self.add_plane and obj.data.users > 1)
        return obj, plan

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        try:
            obj = self._target(context)
            # Data names are shown as they are, never translated.
            target = iface('Reference object: {}') if self.add_plane else iface('Target object: {}')
            layout.label(text=target.format(obj.name), translate=False)
            material = obj.active_material.name if obj.active_material else iface('None, one will be created')
            layout.label(text=iface('Current material: {}').format(material), translate=False)
        except ValueError as exc:
            layout.label(text=str(exc), icon='ERROR', translate=False)

        if self.source_type == 'EXISTING':
            layout.prop_search(self, 'image_name', bpy.data, 'images', text='Image', text_ctxt=CONTEXT)
        elif self.source_type == 'NEW':
            layout.prop(self, 'canvas_name')
            layout.prop(self, 'canvas_size')
            layout.prop(self, 'color_mode')
        else:
            layout.label(text='Choose an image or Aseprite source file', text_ctxt=CONTEXT)
            layout.prop(self, 'relative')

        row = layout.row()
        row.enabled = context.mode == 'OBJECT' or self.add_plane
        row.prop(self, 'add_plane')
        if context.mode != 'OBJECT':
            layout.label(text='Switch to Object Mode to add a plane', text_ctxt=CONTEXT, icon='INFO')
        layout.prop(self, 'create_material')
        if self.add_plane:
            layout.prop(self, 'plane_width')
            layout.label(text='Applies only to the new plane, at the 3D cursor', text_ctxt=CONTEXT)
            if not self.create_material:
                layout.label(text='Uses a copy of the current material, or creates one if there is none', text_ctxt=CONTEXT)
        else:
            layout.label(text='Base Color and Alpha will use the chosen image', text_ctxt=CONTEXT)
            if self.create_material:
                layout.label(text='Replaces the active material slot and keeps the others', text_ctxt=CONTEXT)
            else:
                layout.label(text='A shared material is copied; only this object changes', text_ctxt=CONTEXT)

    def invoke(self, context, event):
        self._target_ref = context.active_object
        self.target_name = context.active_object.name
        self.file_session = addon.state.identifier
        if not self.properties.is_property_set('add_plane'):
            self.add_plane = addon.state.texture_add_plane
        if not self.properties.is_property_set('create_material'):
            self.create_material = addon.state.texture_create_material
        self.relative = addon.prefs.use_relative_path
        if self.source_type == 'EXISTING' and not self.image_name:
            from .image import uv_image_candidates
            _images, preferred = uv_image_candidates(context)
            if preferred is not None:
                self.image_name = preferred.name
        if self.source_type == 'FILE':
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=iface(_TITLES[self.source_type]), confirm_text=iface('Apply Texture'))

    def execute(self, context):
        source = edit = assignment = plane = plane_mesh = None
        original_selection = list(context.selected_objects)
        original_active = context.view_layer.objects.active
        try:
            obj, plan = self._preflight(context)
            source = prepare_source(
                context, source_type=self.source_type, image_name=self.image_name,
                filepath=self.filepath, canvas_name=self.canvas_name,
                canvas_size=tuple(self.canvas_size), color_mode=self.color_mode,
                relative=self.relative)
            # A file browser or connection operation can outlive selection or
            # file changes. Resolve the captured target again, never the new active.
            current_obj, plan = self._preflight(context)
            if current_obj != obj:
                raise ValueError(rpt('The target object changed. Start Apply Texture again'))
            edit = plan.apply(source.image)
            if self.add_plane:
                plane, plane_mesh = _make_plane(context, source.image, source.canvas_size, self.plane_width)
                plane.data.materials.append(edit.material)
                for selected in list(context.selected_objects):
                    selected.select_set(False)
                plane.select_set(True)
                context.view_layer.objects.active = plane
                target = plane
            else:
                assignment = _assign_material(obj, edit.material)
                target = obj

            addon.state.texture_add_plane = self.add_plane
            addon.state.texture_create_material = self.create_material
            util.refresh()
            if source.pending_sync:
                message = rpt('Connected "{}" to the material of "{}"; waiting for pixels from Aseprite')
            else:
                message = rpt('Connected "{}" to the material of "{}"')
            self.report({'INFO'}, message.format(source.image.name, target.name))
            if not self.add_plane and not len(obj.data.uv_layers):
                self.report({'WARNING'}, rpt('The texture is connected, but this object has no UVs yet. Unwrap it to place the image'))
            return {'FINISHED'}
        except Exception as exc:
            cleanup_errors = []
            for action in (
                (lambda: assignment.restore()) if assignment else None,
                (lambda: _remove_new_plane(plane, plane_mesh)) if plane or plane_mesh else None,
                (lambda: _rollback_material(edit)) if edit else None,
                (lambda: source.discard()) if source else None,
            ):
                if action is not None:
                    try:
                        action()
                    except Exception as cleanup_error:
                        cleanup_errors.append(str(cleanup_error))
            if plane is not None:
                try:
                    for selected in original_selection:
                        selected.select_set(True)
                    context.view_layer.objects.active = original_active
                except (ReferenceError, RuntimeError):
                    pass
            if cleanup_errors:
                message = rpt('Could not apply the texture: {}; problems while restoring data: {}').format(
                    exc, rpt(', ').join(cleanup_errors))
            else:
                message = rpt('Could not apply the texture: {}').format(exc)
            self.report({'ERROR'}, message)
            return {'CANCELLED'}
