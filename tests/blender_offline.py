"""Offline regression tests for Pribambase Modern (no Aseprite connection).

Run from a clean, isolated Blender profile after `python3 build.py` has
unpacked pribambase/vendor, for example:

    BLENDER_USER_RESOURCES=/tmp/pb_profile blender -b --factory-startup \
        --python-exit-code 1 --python tests/blender_offline.py

The script never saves over a user file; it only writes one PNG to TMPDIR.
Most cases run with the interface language set to Traditional Chinese
(zh_HANT), so their Chinese assertions check exactly what users see; the
language cases at the end switch between languages and translation toggles.
"""
import os
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if not (ROOT / 'pribambase' / 'vendor').is_dir():
    raise SystemExit('Run python3 build.py first: pribambase/vendor is missing')
addon_utils.enable('pribambase', default_set=True, handle_error=None)
VIEW = bpy.context.preferences.view
VIEW.language = 'zh_HANT'

# Never start or contact a real Aseprite from these tests: without a connection
# the add-on would otherwise launch the user's own Aseprite.
sys.modules['pribambase.image'].launch_ase = lambda: False
sys.modules['pribambase.setup'].SB_OT_launch.execute = lambda self, context: {'CANCELLED'}

from pribambase.addon import addon  # noqa: E402
from pribambase.image import SB_OT_sprite_purge, SB_OT_uv_send  # noqa: E402
from pribambase.messaging import encode  # noqa: E402

RESULTS = []


def case(fn):
    VIEW.language = 'zh_HANT'
    VIEW.use_translate_interface = VIEW.use_translate_tooltips = VIEW.use_translate_reports = True
    VIEW.use_translate_new_dataname = True
    try:
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images,
                     bpy.data.actions, bpy.data.node_groups):
            for item in list(coll):
                coll.remove(item)
        fn()
        RESULTS.append(('PASS', fn.__name__, ''))
        print('PASS', fn.__name__)
    except Exception as exc:
        RESULTS.append(('FAIL', fn.__name__, repr(exc)))
        print('FAIL', fn.__name__, repr(exc))
        traceback.print_exc()
    return fn


def tri_object(name, material=None, mesh=None):
    if mesh is None:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 0, 1)], [], [(0, 1, 2)])
        mesh.uv_layers.new(name='UVMap').data.foreach_set('uv', [0.1, 0.2, 0.9, 0.2, 0.1, 0.8])
        if material:
            mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def activate(obj):
    bpy.context.view_layer.update()
    for o in bpy.context.scene.objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def base_color_image(material):
    shader = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    color, alpha = shader.inputs['Base Color'].links, shader.inputs['Alpha'].links
    return (color[0].from_node.image if color else None,
            alpha[0].from_node.image if alpha else None,
            color[0].from_node.interpolation if color else None)


# ---------------------------------------------------------------- texture apply

@case
def test_enable_disable_cycle():
    addon_utils.disable('pribambase', default_set=True)
    addon_utils.enable('pribambase', default_set=True, handle_error=None)
    assert hasattr(bpy.ops.pribambase, 'texture_apply')
    assert hasattr(bpy.types.Image, 'sb_props')


@case
def test_existing_image_into_new_material_keeps_uv():
    img = bpy.data.images.new('paint', 16, 8)
    obj = tri_object('A')
    activate(obj)
    uv_before = [tuple(d.uv) for d in obj.data.uv_layers[0].data]
    assert bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name='paint') == {'FINISHED'}
    assert base_color_image(obj.active_material) == (img, img, 'Closest')
    assert [tuple(d.uv) for d in obj.data.uv_layers[0].data] == uv_before


@case
def test_shared_material_is_copied_and_original_untouched():
    img = bpy.data.images.new('paint', 8, 8)
    shared = bpy.data.materials.new('Shared')
    a, b = tri_object('A', shared), tri_object('B', shared)
    activate(a)
    nodes_before = len(shared.node_tree.nodes)
    assert bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name='paint') == {'FINISHED'}
    assert a.active_material != shared and b.active_material == shared
    assert len(shared.node_tree.nodes) == nodes_before
    assert base_color_image(a.active_material)[0] == img


@case
def test_shared_mesh_material_change_stays_local():
    bpy.data.images.new('paint', 8, 8)
    mat = bpy.data.materials.new('M')
    a = tri_object('A', mat)
    b = tri_object('B', mesh=a.data)
    activate(a)
    assert bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name='paint') == {'FINISHED'}
    assert b.active_material == mat
    assert a.material_slots[0].link == 'OBJECT'


@case
def test_add_plane_and_create_material():
    img = bpy.data.images.new('wide', 32, 16)
    mat = bpy.data.materials.new('M')
    a = tri_object('A', mat)
    activate(a)
    assert bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name='wide', add_plane=True,
                                            create_material=True, plane_width=4.0) == {'FINISHED'}
    plane = bpy.context.view_layer.objects.active
    assert plane != a and a.active_material == mat
    xs = [v.co.x for v in plane.data.vertices]
    zs = [v.co.z for v in plane.data.vertices]
    assert abs(max(xs) - min(xs) - 4.0) < 1e-6 and abs(max(zs) - min(zs) - 2.0) < 1e-6
    assert base_color_image(plane.active_material)[0] == img


@case
def test_ambiguous_material_rejected_without_change():
    bpy.data.images.new('paint', 8, 8)
    mat = bpy.data.materials.new('Mix')
    tree = mat.node_tree
    out = next(n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL')
    mix = tree.nodes.new('ShaderNodeMixShader')
    first = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    second = tree.nodes.new('ShaderNodeBsdfPrincipled')
    tree.links.new(first.outputs[0], mix.inputs[1])
    tree.links.new(second.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs['Surface'])
    a = tri_object('A', mat)
    activate(a)
    n_nodes, n_mats = len(tree.nodes), len(bpy.data.materials)
    try:
        bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name='paint')
        raise AssertionError('expected rejection')
    except RuntimeError:
        pass  # background bpy.ops raises on an ERROR report
    assert len(tree.nodes) == n_nodes and len(bpy.data.materials) == n_mats
    assert a.active_material == mat


@case
def test_file_png_offline():
    src = bpy.data.images.new('disk', 4, 4)
    path = os.path.join(tempfile.gettempdir(), 'pb_offline_test.png')
    src.filepath_raw = path
    src.file_format = 'PNG'
    src.save()
    bpy.data.images.remove(src)
    a = tri_object('A')
    activate(a)
    assert bpy.ops.pribambase.texture_apply(source_type='FILE', filepath=path) == {'FINISHED'}
    img = base_color_image(a.active_material)[0]
    assert img is not None and os.path.samefile(bpy.path.abspath(img.filepath), path)


# ---------------------------------------------------------------- purge

class PurgeHarness:
    """Real invoke/draw/execute code with the dialog replaced by a no-op."""
    poll = SB_OT_sprite_purge.poll
    _get_targets = SB_OT_sprite_purge._get_targets
    invoke = SB_OT_sprite_purge.invoke
    execute = SB_OT_sprite_purge.execute

    def __init__(self, **flags):
        self.remove_anim = self.remove_actions = self.remove_sheet = True
        self.remove_sprite = self.remove_nodes = self.remove_cels = True
        self.reports = []
        for key, value in flags.items():
            setattr(self, key, value)

    def report(self, level, text):
        self.reports.append((set(level), text))


def purge(edit_image, invoke=True, **flags):
    op = PurgeHarness(**flags)
    ctx = SimpleNamespace(edit_image=edit_image, mode='PAINT_TEXTURE',
                          window_manager=SimpleNamespace(invoke_props_dialog=lambda o: {'RUNNING_MODAL'}))
    if invoke:
        op.invoke(ctx, None)
    return op.execute(ctx), op


def rigged_object(name, sprite):
    obj = tri_object(name)
    helper = bpy.data.objects.new(name + ' offset', None)
    bpy.context.scene.collection.objects.link(helper)
    mod = obj.modifiers.new('UV Frame (Pribambase)', 'UV_WARP')
    mod.object_to = helper
    obj['pribambase_frame'] = 0
    obj['_pb_rig_signature'] = 'x'
    obj.sb_props.animation = sprite
    return obj


def sprite_setup(with_original=True):
    sprite = bpy.data.images.new('sprite', 8, 8)
    sheet = bpy.data.images.new('sprite_sheet', 32, 8)
    sheet.sb_props.is_sheet = True
    if with_original:
        sprite.sb_props.sheet = sheet
    animated = rigged_object('Animated', sprite)
    bpy.data.actions.new('sprite_action').sb_props.sprite = sprite
    user_action = bpy.data.actions.new('USER_walk_cycle')
    user_action.use_fake_user = True
    plain = tri_object('UserObject')
    return sprite, sheet, animated, plain


@case
def test_purge_default_flags_cleans_everything_related():
    sprite, sheet, animated, plain = sprite_setup()
    result, op = purge(sprite)
    assert result == {'FINISHED'}, op.reports
    assert 'sprite' not in bpy.data.images and 'sprite_sheet' not in bpy.data.images
    assert 'sprite_action' not in bpy.data.actions and 'USER_walk_cycle' in bpy.data.actions
    assert 'pribambase_frame' not in animated and '_pb_rig_signature' not in animated
    assert 'UV Frame (Pribambase)' not in animated.modifiers and 'Animated offset' not in bpy.data.objects
    assert animated.sb_props.animation is None and 'UserObject' in bpy.data.objects


@case
def test_purge_selected_sheet_without_original_spares_unrelated_data():
    sprite, sheet, animated, plain = sprite_setup(with_original=False)
    result, op = purge(sheet)
    assert result == {'FINISHED'}, op.reports
    assert 'USER_walk_cycle' in bpy.data.actions and 'sprite_action' in bpy.data.actions
    assert 'sprite_sheet' not in bpy.data.images and 'sprite' in bpy.data.images
    assert animated.sb_props.animation == sprite and 'pribambase_frame' in animated
    assert any('WARNING' in level for level, _text in op.reports)


@case
def test_purge_selected_sheet_with_original_removes_sheet_keeps_sprite():
    sprite, sheet, animated, plain = sprite_setup()
    result, op = purge(sheet)
    assert result == {'FINISHED'}, op.reports
    assert 'sprite_sheet' not in bpy.data.images
    assert 'sprite' in bpy.data.images  # invoke turns remove_sprite off for a sheet
    assert 'sprite_action' not in bpy.data.actions and 'USER_walk_cycle' in bpy.data.actions


@case
def test_purge_exec_without_invoke_resolves_targets():
    sprite, sheet, animated, plain = sprite_setup()
    result, op = purge(sprite, invoke=False, remove_anim=False, remove_actions=False)
    assert result == {'FINISHED'}, op.reports
    assert 'sprite' not in bpy.data.images and 'sprite_sheet' not in bpy.data.images


@case
def test_purge_layer_group_and_cels():
    tree = bpy.data.node_groups.new('layers', 'ShaderNodeTree')
    cels = []
    for i in range(2):
        image = bpy.data.images.new(f'cel{i}', 4, 4)
        image.sb_props.is_layer = True
        cels.append(image)
        tree.nodes.new('ShaderNodeTexImage').image = image
    tree.nodes.new('ShaderNodeTexImage').image = cels[0]  # same image twice
    other = bpy.data.images.new('other_layer', 4, 4)
    other.sb_props.is_layer = True
    bpy.data.node_groups.new('other_tree', 'ShaderNodeTree').nodes.new('ShaderNodeTexImage').image = other
    result, op = purge(cels[1])
    assert result == {'FINISHED'}, op.reports
    assert 'cel0' not in bpy.data.images and 'cel1' not in bpy.data.images
    assert 'layers' not in bpy.data.node_groups
    assert 'other_layer' in bpy.data.images and 'other_tree' in bpy.data.node_groups


@case
def test_purge_layer_keep_group_when_unchecked():
    tree = bpy.data.node_groups.new('layers', 'ShaderNodeTree')
    image = bpy.data.images.new('cel', 4, 4)
    image.sb_props.is_layer = True
    tree.nodes.new('ShaderNodeTexImage').image = image
    result, op = purge(image, remove_nodes=False)
    assert result == {'FINISHED'}, op.reports
    assert 'cel' not in bpy.data.images and 'layers' in bpy.data.node_groups


# ---------------------------------------------------------------- unrig

@case
def test_unrig_full_and_partial_rigs():
    sprite = bpy.data.images.new('sprite', 8, 8)
    full = rigged_object('Full', sprite)
    activate(full)
    assert bpy.ops.pribambase.spritesheet_unrig() == {'FINISHED'}
    assert full.sb_props.animation is None and 'UV Frame (Pribambase)' not in full.modifiers
    assert 'Full offset' not in bpy.data.objects
    partial = tri_object('Partial')
    partial.sb_props.animation = sprite  # frame property deleted by hand
    activate(partial)
    assert bpy.ops.pribambase.spritesheet_unrig() == {'FINISHED'}
    assert partial.sb_props.animation is None


# ---------------------------------------------------------------- UV reference image

class UVHarness:
    execute = SB_OT_uv_send.execute

    def __init__(self, weight):
        self.size, self.color, self.weight, self.use_cached_lines = (64, 64), (0, 0, 0, 1), weight, False


def uv_pixels(weight):
    import numpy as np
    captured = {}
    original = encode.uv_map
    encode.uv_map = lambda **kwargs: captured.update(kwargs) or b''
    addon._server = SimpleNamespace(send=lambda message: None, connected=True)
    try:
        UVHarness(weight).execute(bpy.context)
    finally:
        encode.uv_map = original
        addon._server = None
    return np.frombuffer(captured['pixels'], dtype=np.uint8).reshape(64, 64, 4)[:, :, 3]


@case
def test_uv_line_weight_applies_and_stays_crisp():
    import gpu
    if hasattr(gpu, 'init'):
        gpu.init()
    obj = tri_object('UV')
    activate(obj)
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    thin, thick = uv_pixels(1), uv_pixels(4)
    assert thin.any(), 'no UV lines drawn'
    assert (thick > 0).sum() > 2.5 * (thin > 0).sum(), ((thin > 0).sum(), (thick > 0).sum())
    for alpha in (thin, thick):
        assert set(alpha[alpha > 0].tolist()) == {255}, 'anti-aliased pixels in pixel-art reference'


@case
def test_pixel_grid_tool_removed():
    # 2.8.3: Pixel Workflow owns the TD grid; this one also reset scene units.
    assert bpy.types.Operator.bl_rna_get_subclass_py('PRIBAMBASE_OT_grid_set') is None
    keyconfig = bpy.context.window_manager.keyconfigs.addon
    assert not any(item.idname == 'pribambase.grid_set'
                   for keymap in keyconfig.keymaps for item in keymap.keymap_items)


def shown(text, kwargs):
    """The text Blender displays for a UILayout call (it translates unless told not to)."""
    if not text or not kwargs.get('translate', True):
        return text
    return bpy.app.translations.pgettext_iface(text, kwargs.get('text_ctxt') or None)


class RecordingLayout:
    """Records displayed labels as (text, icon); accepts every other UILayout call.

    Operator buttons are recorded in `buttons` with the text Blender would show.
    """

    def __init__(self, log, buttons=None):
        object.__setattr__(self, 'log', log)
        object.__setattr__(self, 'buttons', buttons if buttons is not None else [])

    def __getattr__(self, name):
        def call(*args, **kwargs):
            if name == 'label':
                self.log.append((shown(kwargs.get('text', args[0] if args else ''), kwargs), kwargs.get('icon', 'NONE')))
            elif name == 'operator':
                if 'text' in kwargs:
                    self.buttons.append(shown(kwargs['text'], kwargs))
                else:
                    module, op = args[0].split('.')
                    rna = getattr(getattr(bpy.ops, module), op).get_rna_type()
                    self.buttons.append(bpy.app.translations.pgettext_iface(rna.name, rna.translation_context))
                return SimpleNamespace()
            return self
        return call

    def __setattr__(self, name, value):
        pass


@case
def test_panels_show_one_status_row_and_no_fixed_notes():
    # 2.8.4: no version row, one connection row, no fixed notes in 套用貼圖.
    from pribambase import ui
    log = []
    ui.SB_PT_link.draw(SimpleNamespace(layout=RecordingLayout(log)), bpy.context)
    texts = [text for text, _ in log]
    assert not any('Pribambase Modern' in t for t in texts), texts
    status = [(t, i) for t, i in log if i in ('UNLINKED', 'CHECKMARK', 'SORTTIME')]
    assert status == [('已停止', 'UNLINKED')], log
    obj = tri_object('PanelCube', bpy.data.materials.new('PanelMat'))
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    for add_plane in (False, True):
        addon.state.texture_add_plane = add_plane
        log = []
        ui.draw_texture_setup(RecordingLayout(log), bpy.context)
        texts = [text for text, _ in log]
        assert texts[0] == '套用貼圖到物件', texts
        assert not any(t.startswith('只') for t in texts), texts
    addon.state.texture_add_plane = False


# ---------------------------------------------------------------- languages (2.9.0)

OTHER_LANGUAGES = ('en_US', 'ja_JP', 'zh_HANS', 'de_DE')


def i18n_module():
    return sys.modules['pribambase.i18n']


def addon_strings():
    """(context, English) for every label, name and tooltip the registered classes declare."""
    import pribambase
    labels, tips = set(), set()
    for cls in pribambase.classes:
        rna = cls.bl_rna
        if issubclass(cls, (bpy.types.Panel, bpy.types.Menu)):
            labels.add((cls.bl_translation_context, cls.bl_label))
        if issubclass(cls, bpy.types.Operator):
            module, name = cls.bl_idname.split('.')
            rna = getattr(getattr(bpy.ops, module), name).get_rna_type()
            labels.add((rna.translation_context, rna.name))
            if getattr(cls, 'bl_description', ''):  # empty: Blender shows "(undocumented operator)"
                tips.add(rna.description)
        declared = cls.__dict__.get('__annotations__', {})
        for prop in rna.properties:
            keywords = getattr(declared.get(prop.identifier), 'keywords', {})
            if 'name' in keywords or 'items' in keywords:
                if 'name' in keywords:
                    labels.add((prop.translation_context, prop.name))
                if prop.description:
                    tips.add(prop.description)
                if prop.type == 'ENUM':
                    for item in prop.enum_items:
                        if item.name:
                            labels.add((prop.translation_context, item.name))
                        if item.description:
                            tips.add(item.description)
    return labels, tips


def panel_text(draw, context=None):
    log, buttons = [], []
    draw(RecordingLayout(log, buttons), context or bpy.context)
    return [text for text, _ in log], buttons


def draw_link(layout, context):
    from pribambase import ui
    ui.SB_PT_link.draw(SimpleNamespace(layout=layout), context)


def draw_apply_box(layout, context):
    from pribambase import ui
    ui.draw_texture_setup(layout, context)


@case
def test_translation_table_is_consistent():
    i18n = i18n_module()
    assert i18n.CONFLICTS == [], i18n.CONFLICTS
    for english, chinese in i18n.LABELS + i18n.DATA_NAMES + i18n.MESSAGES:
        assert english.count('{}') == chinese.count('{}'), english
    assert i18n.LOCALES == ('zh_HANT',)


@case
def test_every_declared_string_is_translated_for_zh_hant():
    i18n = i18n_module()
    labels, tips = addon_strings()
    exempt = {'RGBA'}
    for context, english in labels:
        assert context == i18n.CONTEXT, (context, english)
        if english not in exempt:
            assert bpy.app.translations.pgettext_iface(english, context) != english, english
    for english in tips:
        assert bpy.app.translations.pgettext_tip(english, i18n.CONTEXT) != english, english
        # Blender looks some tooltips up in the default context.
        assert bpy.app.translations.pgettext_tip(english) != english, english


@case
def test_other_languages_show_english():
    i18n = i18n_module()
    labels, tips = addon_strings()
    for language in OTHER_LANGUAGES:
        VIEW.language = language
        for context, english in labels:
            assert bpy.app.translations.pgettext_iface(english, context) == english, (language, english)
        for english, _ in i18n.MESSAGES:
            # Default-context lookups must not pick up Blender's own catalog either.
            assert bpy.app.translations.pgettext_tip(english) == english, (language, english)
            assert bpy.app.translations.pgettext_rpt(english, i18n.CONTEXT) == english, (language, english)


@case
def test_blender_catalog_never_overrides_zh_hant_tooltips():
    i18n = i18n_module()
    i18n.unregister()
    try:
        leaked = [english for english, _ in i18n.MESSAGES if bpy.app.translations.pgettext_tip(english) != english]
    finally:
        i18n.register()
    assert leaked == [], leaked


@case
def test_panels_follow_the_interface_language():
    addon._server = None
    addon.connection_message = 'Off'
    obj = tri_object('LangCube', bpy.data.materials.new('LangMat'))
    activate(obj)
    VIEW.language = 'en_US'
    texts, buttons = panel_text(draw_link)
    assert texts[0] == 'Off' and 'Connect' in buttons and 'Full Sync' in buttons, (texts, buttons)
    texts, buttons = panel_text(draw_apply_box)
    assert texts[:3] == ['Apply Texture to Object', 'Active object: LangCube', 'Material: LangMat'], texts
    assert buttons == ['Use Existing Blender Image...', 'Choose Image File...', 'New Aseprite Canvas...'], buttons
    VIEW.language = 'zh_HANT'
    texts, buttons = panel_text(draw_link)
    assert texts[0] == '已停止' and '開始連線' in buttons and '重新完整同步' in buttons, (texts, buttons)
    texts, buttons = panel_text(draw_apply_box)
    assert texts[:3] == ['套用貼圖到物件', '作用中物件：LangCube', '材質：LangMat'], texts
    assert buttons == ['使用 Blender 現有圖片…', '選取磁碟圖片…', '新建 Aseprite 畫布…'], buttons
    VIEW.language = 'ja_JP'
    texts, _ = panel_text(draw_link)
    assert texts[0] == 'Off', texts


@case
def test_data_names_in_labels_are_never_translated():
    # Blender's zh_HANT catalog translates words such as "Image"; data names must stay as they are.
    from pribambase import ui
    assert bpy.app.translations.pgettext_iface('Image') != 'Image', 'pick a word Blender translates'
    image = bpy.data.images.new('Image', 4, 4)
    mat = bpy.data.materials.new('Material')
    mat.node_tree.nodes.new('ShaderNodeTexImage').image = image
    obj = tri_object('Cube', mat)
    obj.sb_props.animation = image
    activate(obj)
    texts, buttons = panel_text(lambda layout, context: ui.draw_material_images(layout, context))
    assert buttons == ['Image'], buttons
    texts, _ = panel_text(lambda layout, context: ui.SB_PT_animation.draw(SimpleNamespace(layout=layout), context))
    assert 'Image' in texts, texts
    texts, _ = panel_text(draw_apply_box)
    assert texts[1:3] == ['作用中物件：Cube', '材質：Material'], texts


@case
def test_translation_toggles_are_respected():
    i18n = i18n_module()
    VIEW.use_translate_interface = False
    texts, buttons = panel_text(draw_link)
    assert texts[0] == 'Off' and 'Connect' in buttons, (texts, buttons)
    assert i18n.iface('Sync') == 'Sync'
    VIEW.use_translate_interface = True
    VIEW.use_translate_tooltips = False
    assert i18n.tip('Begin accepting connections from Aseprite') == 'Begin accepting connections from Aseprite'
    assert i18n.iface('Sync') == '同步'
    VIEW.use_translate_tooltips = True
    VIEW.use_translate_reports = False
    assert i18n.rpt('Invalid animation size') == 'Invalid animation size'
    VIEW.use_translate_reports = True
    assert i18n.rpt('Invalid animation size') == '動畫尺寸無效'


@case
def test_reports_follow_the_language():
    bpy.data.images.new('paint', 8, 8)
    mat = bpy.data.materials.new('Mix')
    tree = mat.node_tree
    out = next(n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL')
    mix = tree.nodes.new('ShaderNodeMixShader')
    tree.links.new(next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED').outputs[0], mix.inputs[1])
    tree.links.new(tree.nodes.new('ShaderNodeBsdfPrincipled').outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs['Surface'])
    activate(tri_object('A', mat))
    messages = {}
    for language in ('zh_HANT', 'en_US'):
        VIEW.language = language
        try:
            bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name='paint')
            raise AssertionError('expected rejection')
        except RuntimeError as exc:
            messages[language] = str(exc)
    assert '無法套用貼圖：目前材質無法唯一判斷要接入的 Principled BSDF' in messages['zh_HANT'], messages
    assert 'Could not apply the texture: The current material has no single Principled BSDF' in messages['en_US'], messages
    sprite, sheet, animated, plain = sprite_setup()
    VIEW.language = 'en_US'
    result, op = purge(sprite)
    assert op.reports[-1][1] == 'Purged: object animations 1, actions 1, images 2, node groups 0', op.reports


@case
def test_purge_report_in_zh_hant_matches_2_8_4():
    sprite, sheet, animated, plain = sprite_setup()
    result, op = purge(sprite)
    assert op.reports[-1][1] == '已清理：物件動畫 1、動作 1、圖片 2、節點群組 0', op.reports


@case
def test_dynamic_text_follows_the_language():
    from pribambase.texture_apply import SB_OT_texture_apply
    from pribambase import props
    sprite = bpy.data.images.new('sprite', 8, 8)
    obj = tri_object('Tagged')
    obj.sb_props.animation = sprite
    obj.animation_data_create()
    for tag in ('__loop__', '__view__'):
        action = bpy.data.actions.new('A' + tag)
        action.sb_props.sprite = sprite
        action.sb_props.tag = tag
    activate(obj)
    names = {}
    for language in ('zh_HANT', 'en_US'):
        VIEW.language = language
        names[language] = ([item[1] for item in props._enum_tag_actions(None, bpy.context)][1:],
                           SB_OT_texture_apply.description(bpy.context, SimpleNamespace(source_type='NEW')))
    assert names['zh_HANT'][0] == ['*循環區段*', '*目前畫面*'], names
    assert names['en_US'][0] == ['*Loop*', '*View*'], names
    assert names['zh_HANT'][1].startswith('新建 Aseprite 畫布'), names
    assert names['en_US'][1].startswith('Create a new Aseprite canvas'), names


@case
def test_switching_language_after_drawing_updates_text():
    addon._server = None
    addon.connection_message = 'Off'
    shown_texts = []
    for language in ('zh_HANT', 'en_US', 'zh_HANT'):
        VIEW.language = language
        texts, buttons = panel_text(draw_link)
        shown_texts.append((texts[0], buttons[-1]))
    assert shown_texts == [('已停止', '開始連線'), ('Off', 'Connect'), ('已停止', '開始連線')], shown_texts


def new_plane_names(language, new_data, image='paint'):
    """Names of the plane, mesh and material that Apply Texture creates."""
    VIEW.language = language
    VIEW.use_translate_new_dataname = new_data
    if image not in bpy.data.images:
        bpy.data.images.new(image, 32, 16)
    activate(tri_object('Base'))
    assert bpy.ops.pribambase.texture_apply(source_type='EXISTING', image_name=image, add_plane=True,
                                            create_material=True) == {'FINISHED'}
    plane = bpy.context.view_layer.objects.active
    return plane, (plane.name, plane.data.name, plane.active_material.name)


@case
def test_new_data_names_follow_the_new_data_translation():
    _, zh = new_plane_names('zh_HANT', True, 'a')
    _, en = new_plane_names('en_US', True, 'b')
    _, off = new_plane_names('zh_HANT', False, 'c')
    assert zh == ('a 平面', 'a 平面', 'a 材質'), zh  # same as 2.8.4
    assert en == ('b Plane', 'b Plane', 'b Material'), en
    assert off == ('c Plane', 'c Plane', 'c Material'), off


@case
def test_existing_data_keeps_its_names_when_the_language_changes():
    plane, before = new_plane_names('zh_HANT', True)
    VIEW.language = 'en_US'
    bpy.context.view_layer.update()
    assert (plane.name, plane.data.name, plane.active_material.name) == before == ('paint 平面', 'paint 平面', 'paint 材質')
    # Stored identifiers never depend on the language.
    assert 'sb_state' in bpy.types.Scene.bl_rna.properties and 'sb_props' in bpy.types.Object.bl_rna.properties


def rig(language, tooltips=True, obj=None):
    VIEW.language = language
    VIEW.use_translate_tooltips = tooltips
    if 'sprite' not in bpy.data.images:
        sprite = bpy.data.images.new('sprite', 8, 8)
        sheet = bpy.data.images.new('sprite_sheet', 8, 8)
        sheet.sb_props.is_sheet = True
        sprite.sb_props.sheet = sheet
    obj = obj or tri_object('Rigged')
    activate(obj)
    assert bpy.ops.pribambase.spritesheet_rig(sprite='sprite', uv_map='__none__', update_nodes=False) == {'FINISHED'}
    return obj, obj.id_properties_ui('pribambase_frame').as_dict().get('description')


@case
def test_frame_description_follows_the_tooltip_language_once():
    _, zh = rig('zh_HANT')
    _, en = rig('en_US')
    _, off = rig('zh_HANT', tooltips=False)
    assert zh == '動畫影格，編號與 Aseprite 時間軸相同', zh  # same as 2.8.4
    assert en == off == 'Animation frame, uses the same numbering as timeline in Aseprite', (en, off)
    # Setting up the animation again keeps the description already stored.
    obj, first = rig('zh_HANT')
    obj.sb_props.animation = None
    _, again = rig('en_US', obj=obj)
    assert again == first == zh, (first, again)


@case
def test_addon_description_in_preferences():
    import pribambase
    english = pribambase.bl_info['description']
    VIEW.language = 'zh_HANT'
    assert bpy.app.translations.pgettext_iface(english) == '使用 Aseprite 為 Blender 繪製像素貼圖，支援貼圖、動畫與 UV 參考同步'
    VIEW.language = 'en_US'
    assert bpy.app.translations.pgettext_iface(english) == english
    assert pribambase.bl_info['author'] == 'lampysprites (original); Laona-max (Modern fork)'


VIEW.language = 'en_US'
failed = [r for r in RESULTS if r[0] == 'FAIL']
print('SUMMARY', len(RESULTS) - len(failed), 'passed', len(failed), 'failed')
addon_utils.disable('pribambase', default_set=True)
if failed:
    raise AssertionError(failed)
print('ALL_PRIBAMBASE_OFFLINE_TESTS_PASSED')
