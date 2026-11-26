import bpy
from bpy.app.translations import pgettext as tr

import numpy as np
from itertools import chain
from typing import List, Tuple

from .ase import BlendMode
from .util import pack_empty_png
from .compat import new_socket, output_sockets
from .addon import addon
import uuid
import json
import hashlib


def create_node_helper():
    """Create helper node group. It calculates the mask of the cel, and does gamma correction for mixing later"""        
    tree:bpy.types.ShaderNodeTree = bpy.data.node_groups.new("PribambaseLayersHelper 2.7", 'ShaderNodeTree')

    new_socket(tree, 'NodeSocketVector', tr("UV"), 'INPUT')
    new_socket(tree, 'NodeSocketColor', tr("Color"), 'INPUT')
    new_socket(tree, 'NodeSocketFloat', tr("Alpha"), 'INPUT')
    new_socket(tree, 'NodeSocketFloat', tr("Layer Opacity"), 'INPUT')

    new_socket(tree, 'NodeSocketColor', tr("Color"), 'OUTPUT')
    new_socket(tree, 'NodeSocketFloat', tr("Alpha"), 'OUTPUT')

    group_in = tree.nodes.new('NodeGroupInput')
    group_in.location = (0, 0)
    group_out = tree.nodes.new('NodeGroupOutput')
    group_out.location = (1200, 0)

    # mask rectangle (0,1)x(0,1) - clear texture stretching outside of the cel
    xyz = tree.nodes.new('ShaderNodeSeparateXYZ')
    xyz.location = (300, 100)

    cmp_x:bpy.types.ShaderNodeMath = tree.nodes.new('ShaderNodeMath')
    cmp_x.location = (450, 200)
    cmp_y:bpy.types.ShaderNodeMath = tree.nodes.new('ShaderNodeMath')
    cmp_y.location = (450, 100)
    cmp_x.operation = cmp_y.operation = 'COMPARE'
    cmp_x.inputs[0].default_value = cmp_y.inputs[0].default_value = 0.5
    cmp_x.inputs[1].default_value = cmp_y.inputs[1].default_value = 0.5
    cmp_x.inputs[2].default_value = cmp_y.inputs[2].default_value = 0.5

    cmp_and:bpy.types.ShaderNodeMath = tree.nodes.new('ShaderNodeMath')
    cmp_and.location = (600, 100)
    cmp_and.operation = 'MINIMUM'

    # Using string key breaks some localizations (i.e. ZH), so use indices for ins/outs everywhere!
    tree.links.new(group_in.outputs[0], xyz.inputs[0]) # UV : Vector
    tree.links.new(xyz.outputs[0], cmp_x.inputs[0]) # X : Value
    tree.links.new(xyz.outputs[1], cmp_y.inputs[0]) # Y : Value
    tree.links.new(cmp_x.outputs[0], cmp_and.inputs[0]) # Value : Arg0
    tree.links.new(cmp_y.outputs[0], cmp_and.inputs[1]) # Value : Arg1

    # mix aplhas
    a_ch:bpy.types.ShaderNodeMath = tree.nodes.new('ShaderNodeMath')
    a_ch.location = (750, 100)
    a_layer:bpy.types.ShaderNodeMath = tree.nodes.new('ShaderNodeMath')
    a_layer.location = (900, 100)
    a_ch.operation = a_layer.operation = 'MULTIPLY'

    tree.links.new(cmp_and.outputs[0], a_ch.inputs[0]) # Value : Arg0
    tree.links.new(group_in.outputs[2], a_ch.inputs[1]) # Alpha : Arg1
    tree.links.new(a_ch.outputs[0], a_layer.inputs[0]) # Value : Arg0
    tree.links.new(group_in.outputs[3], a_layer.inputs[1]) # Layer Opacity : Arg1
    tree.links.new(a_layer.outputs[0], group_out.inputs[1]) # Value : Alpha

    # correct color gamma so that mix node blending works same as in ase
    # after blending it should be corrected back
    tree.links.new(group_in.outputs[1], group_out.inputs[0])  # Layer images contain sRGB channel values.


def create_node_exclusion():
    """Create mix node equivalent for exclusion blend mode in ase. The formula for each channel is `C_res = C_src + C_dst - 2*C_src*C_dst`"""        
    tree:bpy.types.ShaderNodeTree = bpy.data.node_groups.new("PribambaseMixExclusion 2.7", 'ShaderNodeTree')

    new_socket(tree, 'NodeSocketFloat', tr("Fac"), 'INPUT')
    new_socket(tree, 'NodeSocketColor', tr("Color1"), 'INPUT')
    new_socket(tree, 'NodeSocketColor', tr("Color2"), 'INPUT')

    new_socket(tree, 'NodeSocketColor', tr("Color"), 'OUTPUT')

    group_in = tree.nodes.new('NodeGroupInput')
    group_in.location = (0, 0)
    group_out = tree.nodes.new('NodeGroupOutput')
    group_out.location = (850, 0)

    fac:bpy.types.ShaderNodeVectorMath = tree.nodes.new('ShaderNodeVectorMath')
    fac.operation = 'SCALE'
    fac.location = (250, 0)
    add:bpy.types.ShaderNodeVectorMath = tree.nodes.new('ShaderNodeVectorMath')
    add.operation = 'ADD'
    add.location = (450, -150)
    mul:bpy.types.ShaderNodeVectorMath = tree.nodes.new('ShaderNodeVectorMath')
    mul.operation = 'MULTIPLY'
    mul.location = (450, 0)
    combine:bpy.types.ShaderNodeVectorMath = tree.nodes.new('ShaderNodeVectorMath')
    combine.operation = 'MULTIPLY_ADD'
    combine.inputs[1].default_value = (-2, -2, -2)
    combine.location = (650, 0)

    tree.links.new(group_in.outputs[0], fac.inputs[3]) # Fac : Scale
    tree.links.new(group_in.outputs[2], fac.inputs[0]) # Color2 : Vector
    tree.links.new(group_in.outputs[1], mul.inputs[0]) # Color1 : Arg0
    tree.links.new(fac.outputs[0], mul.inputs[1]) # Vector : Arg1
    tree.links.new(group_in.outputs[1], add.inputs[0]) # Color1 : Arg0
    tree.links.new(fac.outputs[0], add.inputs[1]) # Vector : Arg1
    tree.links.new(mul.outputs[0], combine.inputs[0]) # Vector : Arg0
    tree.links.new(add.outputs[0], combine.inputs[2]) # Vector: Arg2
    tree.links.new(combine.outputs[0], group_out.inputs[0]) # Vecor : Color


def update_color_outputs(tree, groups):
    wanted = []
    for (name,) in chain([("",)], groups):
        wanted.extend(((f"{name} Color" if name else "Color", 'NodeSocketColor'),
                       (f"{name} Alpha" if name else "Alpha", 'NodeSocketFloat')))
    names = {name for name, _ in wanted}
    for out in output_sockets(tree):
        if out.name not in names:
            tree.interface.remove(out)
    for index, (name, kind) in enumerate(wanted):
        out = next((s for s in output_sockets(tree) if s.name == name), None)
        if out is None:
            out = new_socket(tree, kind, name, 'OUTPUT')
        tree.interface.move(out, index)


def add_layer_image_nodes(tree:bpy.types.ShaderNodeTree, node_x:float, node_y:float, uv_node:bpy.types.ShaderNodeUVMap, \
    x:float, y:float, w:float, h:float, image:bpy.types.Image, opacity:float) \
        -> Tuple[bpy.types.NodeSocketColor, bpy.types.NodeSocketFloat]: # outputs for color and alpha
    """Transform and mask cel image. NOTE this function accepts normalized x/y/w/h/opacity, as in (0.0, 1.0) range"""
    mapping:bpy.types.ShaderNodeMapping = tree.nodes.new('ShaderNodeMapping')
    mapping.vector_type = 'TEXTURE'
    mapping.inputs['Location'].default_value = (x, y, 0.0)
    mapping.inputs['Scale'].default_value = (w, h, 0.0)
    mapping.location = (node_x, node_y)

    image_node:bpy.types.ShaderNodeTexImage = tree.nodes.new('ShaderNodeTexImage')
    image_node.location = (node_x + 200, node_y)
    image_node.image = image
    image_node.interpolation = 'Closest'

    helper:bpy.types.ShaderNodeGroup = tree.nodes.new('ShaderNodeGroup')
    helper.location = (node_x + 500, node_y)
    helper.node_tree = bpy.data.node_groups["PribambaseLayersHelper 2.7"]
    helper.inputs[3].default_value = opacity # Layer Opacity

    tree.links.new(uv_node.outputs[0], mapping.inputs[0]) # UV : Vector
    tree.links.new(mapping.outputs[0], helper.inputs[0]) # Vector : UV
    tree.links.new(mapping.outputs[0], image_node.inputs[0]) # Vector : Vector
    tree.links.new(image_node.outputs[0], helper.inputs[1]) # Color : Color
    tree.links.new(image_node.outputs[1], helper.inputs[2]) # Alpha : Alpha

    return (helper.outputs[0], helper.outputs[1]) # Color: Alpha


def add_mix_nodes(tree:bpy.types.ShaderNodeTree, node_x:float, node_y:float, blend_mode:str, \
    color1:bpy.types.NodeSocketColor, alpha1:bpy.types.NodeSocketFloat, \
    color2:bpy.types.NodeSocketColor, alpha2:bpy.types.NodeSocketFloat) \
        -> Tuple[bpy.types.NodeSocketColor, bpy.types.NodeSocketFloat]: # outputs for color and alpha
    """Nodes for mixing RGB components and alpha"""

    mix:bpy.types.ShaderNode = None
    if blend_mode == 'EXCLUSION':
        if "PribambaseMixExclusion 2.7" not in bpy.data.node_groups:
            create_node_exclusion()
        mix = tree.nodes.new('ShaderNodeGroup')
        mix.node_tree = bpy.data.node_groups["PribambaseMixExclusion 2.7"]
    else:
        mix = tree.nodes.new('ShaderNodeMixRGB')
        mix.blend_type = 'OVERLAY' if blend_mode == 'HARD_LIGHT' else blend_mode
        mix.use_clamp = True
    mix.location = (node_x, node_y + 200)

    def math_node(operation, a, b, offset):
        node = tree.nodes.new('ShaderNodeMath')
        node.operation = operation
        node.location = (node_x + offset * 170, node_y - 120)
        for value, socket in zip((a,b), node.inputs):
            if isinstance(value, (int,float)):socket.default_value=value
            else:tree.links.new(value,socket)
        return node.outputs[0]

    inv = math_node('SUBTRACT',1,alpha1,0)
    remainder = math_node('MULTIPLY',inv,alpha2,1)
    alpha = math_node('ADD',alpha1,remainder,2)
    factor = math_node('DIVIDE',alpha2,alpha,3)  # Blender returns zero for 0/0.
    # First evaluate the blend mode in sRGB, then perform straight-alpha over.
    mix.inputs[0].default_value = 1.0
    tree.links.new(color1, mix.inputs[1])
    tree.links.new(color2, mix.inputs[2])
    if blend_mode == 'HARD_LIGHT':
        tree.links.new(color2,mix.inputs[1])
        tree.links.new(color1,mix.inputs[2])
    inner = tree.nodes.new('ShaderNodeMixRGB')
    inner.blend_type = 'MIX'
    inner.location = (node_x+200,node_y+200)
    tree.links.new(alpha1,inner.inputs[0])
    tree.links.new(color2,inner.inputs[1])
    tree.links.new(mix.outputs[0],inner.inputs[2])
    outer = tree.nodes.new('ShaderNodeMixRGB')
    outer.blend_type = 'MIX'
    outer.location = (node_x+400,node_y+200)
    tree.links.new(factor,outer.inputs[0])
    tree.links.new(color1,outer.inputs[1])
    tree.links.new(inner.outputs[0],outer.inputs[2])
    return outer.outputs[0], alpha


def add_gamma_nodes(tree, node_x, node_y, gamma, color_in):
    """Exact sRGB channel decoding after Aseprite-style nonlinear blending."""
    sep=tree.nodes.new('ShaderNodeSeparateColor')
    comb=tree.nodes.new('ShaderNodeCombineColor')
    sep.location=(node_x,node_y);comb.location=(node_x+600,node_y)
    tree.links.new(color_in,sep.inputs[0])
    for channel in range(3):
        def math_node(op,a,b,column):
            node=tree.nodes.new('ShaderNodeMath');node.operation=op
            node.location=(node_x+100*column,node_y-350*channel)
            node.hide=True
            for val,sock in zip((a,b),node.inputs):
                if isinstance(val,(int,float)):sock.default_value=val
                else:tree.links.new(val,sock)
            return node.outputs[0]
        value=sep.outputs[channel]
        low=math_node('DIVIDE',value,12.92,1)
        high=math_node('ADD',value,.055,1)
        high=math_node('DIVIDE',high,1.055,2)
        high=math_node('POWER',high,2.4,3)
        condition=math_node('GREATER_THAN',value,.04045,2)
        delta=math_node('SUBTRACT',high,low,4)
        delta=math_node('MULTIPLY',delta,condition,5)
        result=math_node('ADD',low,delta,6)
        tree.links.new(result,comb.inputs[channel])
    return comb.outputs[0]


def update_layers(tree:bpy.types.ShaderNodeTree, sprite_name:str, sprite_width:int, sprite_height:int, groups:List, layers:List):
    if "PribambaseLayersHelper 2.7" not in bpy.data.node_groups:
        create_node_helper()

    # this must happen before clearing the node tree. the function checks the existing nodes
    images = update_images(tree, sprite_name, layers)

    # Pixel-only updates keep all existing nodes, sockets and external links.
    signature = json.dumps((sprite_width, sprite_height, groups, [list(layer[:-1]) for layer in layers]))
    if tree.get('_pb_structure') == signature:
        return
    tree.nodes.clear()
    update_color_outputs(tree, groups)

    group_out = tree.nodes.new('NodeGroupOutput')
    group_out.location = (3250, 0)

    uv:bpy.types.ShaderNodeUVMap = tree.nodes.new('ShaderNodeUVMap')

    # cels
    last_out_color = None
    last_out_alpha = None
    last_group_color = None
    last_group_alpha = None

    for i in range(len(layers)):
        _idx, blend, opacity, group, x, y, w, h, _name, _pixels = layers[i]
        layer_image = images[i]

        node_y = i * -500

        mix = BlendMode(blend).toMix()
        x, y, w, h = x / sprite_width, y / sprite_height, max(1,w) / sprite_width, max(1,h) / sprite_height
        y = (1.0 - y - h)
    
        layer_out_color, layer_out_alpha = add_layer_image_nodes(tree, 300, node_y, uv, \
            x, y, w, h, layer_image, opacity / 255)
        
        # top level layer
        if last_out_color:
            last_out_color, last_out_alpha = add_mix_nodes(tree, 1100, node_y + 150, mix, \
                last_out_color, last_out_alpha, layer_out_color, layer_out_alpha)
        else:
            # bottomest layer in the sprite
            last_out_color = layer_out_color
            last_out_alpha = layer_out_alpha

        # mix groups separately
        if group != 0:
            next_group = layers[i + 1][3] if i < len(layers) - 1 else -1

            if last_group_color:
                last_group_color, last_group_alpha = add_mix_nodes(tree, 1800, node_y + 150, mix, \
                    last_group_color, last_group_alpha, layer_out_color, layer_out_alpha)
            else:
                last_group_color = layer_out_color
                last_group_alpha = layer_out_alpha
            
            if group != next_group:
                (group_name, ) = groups[group - 1]
                gamma_out = add_gamma_nodes(tree, 2500, (group + 1) * -200, 2.2, last_group_color)
                tree.links.new(gamma_out, group_out.inputs[f"{group_name} Color"])
                tree.links.new(last_group_alpha, group_out.inputs[f"{group_name} Alpha"])
                last_group_color = None
                last_group_alpha = None

    if last_out_color is None:
        tree['_pb_structure'] = signature
        return
    gamma_out = add_gamma_nodes(tree, 2500, 0, 2.2, last_out_color)
    tree.links.new(gamma_out, group_out.inputs[0]) # Color
    tree.links.new(last_out_alpha, group_out.inputs[1]) # Alpha

    tree["_pb_structure"] = signature
    tree.nodes.update()
    tree.links.update()
    tree.update_tag()


def update_images(tree, sprite_name, layers):
    owner = tree.get('_pb_uid')
    if not owner or any(g != tree and g.get('_pb_uid') == owner for g in bpy.data.node_groups):
        owner = uuid.uuid4().hex
        tree['_pb_uid'] = owner
    known = {image.get('_pb_layer'): image for image in bpy.data.images if image.get('_pb_owner') == owner}
    images = []
    for idx, _blend, _opacity, _group, _x, _y, w, h, name, pixels in layers:
        image = known.get(idx)
        if image is None:
            image = bpy.data.images.new(f"{bpy.path.basename(sprite_name)}:{name}", max(1,w), max(1,h), alpha=True)
            image['_pb_owner'] = owner
            image['_pb_layer'] = idx
            image.sb_props.is_layer = True
        image['_pb_source'] = sprite_name
        image.colorspace_settings.name = 'Non-Color'
        digest = hashlib.blake2b(pixels, digest_size=16).hexdigest()
        if image.get('_pb_pixels') != digest or image.size[:] != (max(1,w), max(1,h)):
            if image.size[:] != (max(1,w), max(1,h)):
                image.scale(max(1,w), max(1,h))
            if pixels:
                data = np.frombuffer(pixels, dtype=np.uint8).reshape(h,w,4)[::-1].astype(np.float32).ravel()
                data *= 1 / 255
                image.pixels.foreach_set(data)
            else:
                image.pixels.foreach_set([0.0,0.0,0.0,0.0])
            image.update()
            image.update_tag()
            image['_pb_pixels'] = digest
            image['_pb_synced'] = True
            if image.packed_file is None or addon.prefs.save_after_sync:
                image.pack()
        images.append(image)
    return images


def find_tree(layer:bpy.types.Image) -> bpy.types.ShaderNodeTree:
    return next((tree \
        for tree in bpy.data.node_groups if tree.type == 'SHADER' \
            for node in tree.nodes if node.type == 'TEX_IMAGE' and node.image == layer), None)
