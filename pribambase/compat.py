"""Blender 5.2 adapters; RNA access stays on Blender's main thread."""
from bpy_extras import anim_utils

from .i18n import rpt


def action_slot(action):
    return next((s for s in action.slots if s.target_id_type == 'OBJECT'), None) or action.slots.new('OBJECT', 'Sprite')


def action_curves(action):
    return anim_utils.action_ensure_channelbag_for_slot(action, action_slot(action)).fcurves


def assign_action(obj, action):
    data = obj.animation_data_create()
    data.action = action
    if action:
        data.action_slot = action_slot(action)


def socket(node, identifier):
    return next(s for s in node.inputs if s.identifier == identifier)


def new_socket(tree, kind, name, direction):
    return tree.interface.new_socket(name=name, in_out=direction, socket_type=kind)


def output_sockets(tree):
    return [s for s in tree.interface.items_tree if s.item_type == 'SOCKET' and s.in_out == 'OUTPUT']


def tag_frames(frames, first, last, repeats, direction):
    if not frames or not 0 <= first <= last < len(frames):
        raise ValueError(rpt('Invalid animation tag range'))
    forward = list(frames[first:last + 1])
    if direction in (1, 3):
        forward.reverse()
    if direction in (2, 3):
        if repeats == 0:
            result = forward + forward[-2:0:-1]
        else:
            result = list(forward)
            for turn in range(1, repeats):
                leg = list(reversed(forward)) if turn % 2 else list(forward)
                result.extend(leg[1:])
    else:
        result = forward * max(1, repeats)
    return result + [result[-1]]
