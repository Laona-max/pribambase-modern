"""Acquire an exact image reference for material texture assignment.

Only prepare_source() performs application work. Network requests are queued,
not acknowledged: pending_sync never means that Aseprite has returned pixels.
"""
from __future__ import annotations

from dataclasses import dataclass
import operator
from os import path

import bpy

from . import ase, util
from .addon import addon
from .messaging import encode
from .i18n import rpt


_MAX_RGBA_BYTES = 256 * 1024 * 1024
_NATIVE_EXTENSIONS = {'.ase', '.aseprite'}
_COLOR_MODES = {'rgba': 0, 'indexed': 1, 'gray': 2}


@dataclass
class TextureSource:
    image: bpy.types.Image | None
    canvas_size: tuple[int, int]
    pending_sync: bool = False
    created: bool = False

    def discard(self) -> bool:
        """Remove only this call's unused image; never unlink a real user.

        This rolls back local data only. An already queued Aseprite request
        cannot be withdrawn through the current wire protocol.
        """
        if not self.created or self.image is None:
            return False
        image = self.image
        try:
            current = bpy.data.images.get(image.name)
            if current is None or current.as_pointer() != image.as_pointer():
                return False
            # pack_empty_png may give our new image a fake user according to
            # the user's preference. That alone is not an external user.
            fake_user = bool(image.use_fake_user)
            if image.users > int(fake_user):
                return False
            if fake_user:
                image.use_fake_user = False
            if image.users:
                if fake_user:
                    image.use_fake_user = True
                return False
            bpy.data.images.remove(image)
        except (ReferenceError, RuntimeError):
            return False
        self.image = None
        self.created = False
        self.pending_sync = False
        return True

    cleanup = discard


def _validated_size(value) -> tuple[int, int]:
    try:
        if len(value) != 2 or any(isinstance(v, bool) for v in value):
            raise ValueError
        width, height = (operator.index(v) for v in value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(rpt('The texture size must be two integers (width, height)')) from None
    if not 1 <= width <= 65535 or not 1 <= height <= 65535:
        raise ValueError(rpt('Texture width and height must be between 1 and 65535 pixels'))
    if width * height * 4 > _MAX_RGBA_BYTES:
        raise ValueError(rpt('The texture exceeds the 256 MiB sync size limit. Use a smaller canvas'))
    return width, height


def _absolute_path(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(rpt('Please choose an image or Aseprite source file'))
    value = path.expanduser(value)
    if value.startswith('//'):
        value = bpy.path.abspath(value)
    return path.normpath(path.abspath(value))


def _path_key(value: str) -> str | None:
    """Compare full paths, including equivalent symlink spellings.

    Unsaved document names such as Texture.001 are not filesystem paths.
    Keep the representative's own wire name when reusing a matching image.
    """
    if not isinstance(value, str) or not value:
        return None
    value = path.expanduser(value)
    if value.startswith('//'):
        value = bpy.path.abspath(value)
    if not path.isabs(value):
        return None
    return path.normcase(path.realpath(value))


def _image_path_matches(image, key: str) -> bool:
    props = image.sb_props
    values = (props.source_abs, image.get('_pb_source', '')) if props.source else (
        props.sync_name, image.filepath, image.get('_pb_source', ''))
    return any(_path_key(value) == key for value in values)


def _validate_plain_image(image) -> tuple[int, int]:
    if image is None:
        raise ValueError(rpt('Choose the image to use first'))
    if image.source not in {'FILE', 'GENERATED'} or image.type not in {'IMAGE', 'UV_TEST'}:
        raise ValueError(rpt('Only single images are supported. Export movies, UDIM tiles and render results as ordinary images first'))
    props = image.sb_props
    if props.is_layer or props.is_sheet or props.sheet or {'SHEET', 'LAYERS'} & set(props.sync_flags):
        raise ValueError(rpt('This image belongs to an animation or layer sync. Choose an ordinary single image; the existing sync setup is kept'))
    return _validated_size(tuple(image.size))


def _find_file_representative(filepath: str):
    key = _path_key(filepath)
    # A layer group and a flattened image cannot safely advertise the same
    # wire identity with different flags. Do not silently change modes.
    for group in bpy.data.node_groups:
        if group.type == 'SHADER' and group.sb_props.source:
            if _path_key(group.sb_props.source_abs) == key:
                raise ValueError(rpt('This file already uses layer sync. Choose an ordinary single image; the existing layer setup is not changed'))
    matches = []
    for image in bpy.data.images:
        if _image_path_matches(image, key):
            _validate_plain_image(image)
            matches.append(image)
    return next(iter(matches), None)


def _pending_dimensions(image, ordinary_size):
    if image.sb_props.needs_save and not image.get('_pb_synced', False):
        requested = image.get('_pb_canvas_size')
        if requested is not None:
            return _validated_size(requested)
        source = image.sb_props.source_abs
        if source and path.splitext(source)[1].lower() in _NATIVE_EXTENSIONS and path.isfile(source):
            try:
                size, _mode = ase.info(source)
            except Exception as exc:
                raise ValueError(rpt('Could not read the Aseprite canvas size: {}').format(exc)) from exc
            return _validated_size(size)
    return ordinary_size


def _ensure_connection():
    # Local import keeps this helper usable from image.py without a cycle.
    from .image import launch_ase
    if not launch_ase() or not addon.connected or addon.server is None:
        raise RuntimeError(rpt('Not connected to Aseprite, so the texture was not applied. Open Pribambase Sync and try again'))


def _queue_request(message):
    server = addon.server
    if server is None or not addon.connected:
        raise RuntimeError(rpt('The Aseprite connection was lost; the texture was not applied'))
    # One ordered batch advertises the exact identity before opening/creating
    # its document, without texture-list coalescing changing their order.
    advertised = encode.texture_list(addon.state.identifier, addon.texture_list)
    server.send(encode.batch((advertised, message)))
    if addon.server is not server or not addon.connected:
        raise RuntimeError(rpt('The Aseprite connection was lost; cannot tell whether the open request is still waiting to be sent'))


def _make_stub(name: str, size: tuple[int, int]) -> TextureSource:
    result = TextureSource(None, size, created=True)
    try:
        with util.pause_depsgraph_updates():
            result.image = bpy.data.images.new(name, 1, 1, alpha=True)
            result.image.sb_props.needs_save = True
            result.image['_pb_canvas_size'] = size
            util.pack_empty_png(result.image)
        return result
    except Exception:
        result.discard()
        raise


def prepare_source(context, *, source_type, image_name='', filepath='',
                   canvas_name='Texture', canvas_size=(128, 128),
                   color_mode='rgba', relative=True) -> TextureSource:
    """Prepare EXISTING, FILE or NEW and return its exact image reference.

    EXISTING and ordinary image FILE sources work offline and keep existing
    dirty pixels. Native Aseprite FILE and NEW sources require a connection.
    A pending image can still be 1x1: use canvas_size for plane dimensions.
    The caller owns material changes and may discard() an unused new image
    if a later local operation fails.
    """
    result = None
    try:
        if source_type == 'EXISTING':
            image = bpy.data.images.get(image_name) if isinstance(image_name, str) else None
            size = _validate_plain_image(image)
            size = _pending_dimensions(image, size)
            return TextureSource(image, size, pending_sync=bool(
                image.sb_props.needs_save and not image.get('_pb_synced', False)))

        if source_type == 'FILE':
            source_path = _absolute_path(filepath)
            if not path.isfile(source_path):
                raise ValueError(rpt('The chosen file cannot be found. Choose the image or Aseprite source file again'))
            native = path.splitext(source_path)[1].lower() in _NATIVE_EXTENSIONS
            image = _find_file_representative(source_path)
            if native:
                # Header-only read: no flattened export or source-file write.
                try:
                    size, _mode = ase.info(source_path)
                except Exception as exc:
                    raise ValueError(rpt('Could not read the Aseprite source file: {}').format(exc)) from exc
                size = _validated_size(size)
                if image is not None and image.get('_pb_synced', False):
                    size = _validate_plain_image(image)
                _ensure_connection()
                if image is None:
                    result = _make_stub(path.basename(source_path), size)
                    image = result.image
                    image.sb_props.source_set(source_path, bool(relative))
                else:
                    result = TextureSource(image, size)
                # A reused representative may use another absolute spelling
                # of the same file; callbacks must see its exact sync name.
                wire_path = image.sb_props.sync_name
                if _path_key(wire_path) != _path_key(source_path):
                    raise ValueError(rpt('The sync path of the source file does not match, so the texture was not applied'))
                _queue_request(encode.sprite_open(name=wire_path, flags=set(image.sb_props.sync_flags)))
                result.pending_sync = True
                return result

            if image is not None:
                size = _pending_dimensions(image, _validate_plain_image(image))
                return TextureSource(image, size, pending_sync=bool(
                    image.sb_props.needs_save and not image.get('_pb_synced', False)))
            # check_existing preserves any already-loaded image's unsaved
            # pixel changes; never reload it from disk to force a match.
            before = {item.as_pointer() for item in bpy.data.images}
            image = bpy.data.images.load(source_path, check_existing=True)
            result = TextureSource(image, (1, 1), created=image.as_pointer() not in before)
            result.canvas_size = _validate_plain_image(image)
            return result

        if source_type == 'NEW':
            size = _validated_size(canvas_size)
            if not isinstance(canvas_name, str) or not canvas_name.strip():
                raise ValueError(rpt('Enter a name for the new canvas'))
            if color_mode not in _COLOR_MODES:
                raise ValueError(rpt('Unsupported color mode. Choose RGBA, Indexed or Grayscale'))
            # Validate every source parameter before launching the app or
            # adding any image datablock.
            name = canvas_name.strip()
            _ensure_connection()
            reserved = {identity for identity, _flags in addon.texture_list}
            result = _make_stub(name, size)
            image = result.image
            if image.name in reserved:
                raise ValueError(rpt('The new canvas name conflicts with an existing sync source. Use another name'))
            _queue_request(encode.sprite_new(name=image.name, mode=_COLOR_MODES[color_mode],
                                             size=size, flags=set()))
            result.pending_sync = True
            return result

        raise ValueError(rpt('Unsupported texture source. Choose an existing image, a file or a new canvas'))
    except Exception:
        if result is not None:
            result.discard()
        raise
