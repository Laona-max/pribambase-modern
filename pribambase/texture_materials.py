"""Transactional material edits for the selected-object texture workflow.

``plan_material(material, create_new=False, new_plane=False, force_copy=False)``
only reads data.
``plan.apply(image)`` returns an edit with ``material`` and ``created`` fields.
The caller assigns that material to its target object. To cancel a later step,
restore the object's material assignment first, then call ``edit.rollback()``.
All functions must be called on Blender's main thread.
"""

from dataclasses import dataclass

import bpy

from .i18n import rpt, data


_GRAPH_ERROR = (
    'The current material has no single Principled BSDF to connect to. Check "New Material", '
    'or tidy up the Surface links of the current material first'
)


def _socket(node, identifier, *, output=False):
    sockets = node.outputs if output else node.inputs
    result = next((item for item in sockets if item.identifier == identifier), None)
    if result is None:
        raise ValueError(rpt("The material is missing a required socket: {}").format(identifier))
    return result


def _valid_links(socket):
    return [link for link in socket.links if link.is_valid and not link.is_muted]


def _target_principled(tree):
    """Find the unique top-level shader on the active surface route."""
    if tree is None:
        raise ValueError(rpt(_GRAPH_ERROR))
    outputs = [node for node in tree.nodes
               if node.type == 'OUTPUT_MATERIAL' and node.is_active_output]
    if len(outputs) != 1 or outputs[0].mute:
        raise ValueError(rpt(_GRAPH_ERROR))

    pending = [_socket(outputs[0], 'Surface')]
    seen = set()
    shaders = {}
    while pending:
        input_socket = pending.pop()
        key = input_socket.as_pointer()
        if key in seen:
            continue
        seen.add(key)
        for link in _valid_links(input_socket):
            node = link.from_node
            # Entering groups or following mute passthroughs would require
            # choosing another graph/route. Keep that choice explicit.
            if node.mute or node.type in {'GROUP', 'GROUP_INPUT'}:
                raise ValueError(rpt(_GRAPH_ERROR))
            if node.type == 'BSDF_PRINCIPLED':
                shaders[node.as_pointer()] = node
            elif node.type == 'REROUTE':
                pending.extend(node.inputs)
            else:
                pending.extend(socket for socket in node.inputs
                               if socket.type == 'SHADER')

    if len(shaders) != 1:
        raise ValueError(rpt(_GRAPH_ERROR))
    shader = next(iter(shaders.values()))
    _socket(shader, 'Base Color')
    _socket(shader, 'Alpha')
    return shader


class MaterialEdit:
    """A material mutation receipt; call rollback after undoing assignment."""

    def __init__(self, material, *, created):
        self.material = material
        self.created = created
        self._rolled_back = False
        self._use_nodes = material.use_nodes
        tree = material.node_tree
        self._before_nodes = list(tree.nodes) if tree else []
        self._active = tree.nodes.active if tree else None
        self._selection = [(node, node.select) for node in self._before_nodes]
        self._created_nodes = []
        self._inputs = []
        self._links = []

    def _remember_new_nodes(self):
        before = {node.as_pointer() for node in self._before_nodes}
        self._created_nodes = [node for node in self.material.node_tree.nodes
                               if node.as_pointer() not in before]

    def _remember_inputs(self, *inputs):
        self._inputs = list(inputs)
        self._links = [(link.from_socket, link.to_socket)
                       for input_socket in inputs for link in input_socket.links]

    def rollback(self):
        """Restore an in-place graph, or remove an unused new/copied material.

        Returns False if a created material is still assigned elsewhere. It is
        deliberately not force-unlinked from objects the caller did not restore.
        """
        if self._rolled_back:
            return True

        material = self.material
        if self.created:
            # A copied material can inherit a fake-user flag. It is still
            # disposable when that is its only remaining user.
            if material.users > int(material.use_fake_user):
                return False
            bpy.data.materials.remove(material)
            self._rolled_back = True
            return True

        tree = material.node_tree
        if tree:
            for input_socket in self._inputs:
                for link in list(input_socket.links):
                    tree.links.remove(link)
            for node in reversed(self._created_nodes):
                tree.nodes.remove(node)
            for from_socket, to_socket in self._links:
                tree.links.new(from_socket, to_socket)
            for node, selected in self._selection:
                node.select = selected
            tree.nodes.active = self._active
        material.use_nodes = self._use_nodes
        self._rolled_back = True
        return True


@dataclass(frozen=True)
class MaterialPlan:
    source_material: object
    kind: str

    def apply(self, image):
        """Create/update the graph and return a reversible MaterialEdit."""
        if image is None:
            raise ValueError(rpt("Choose the image to apply first"))

        if self.kind == 'FRESH':
            # Named once, in the language of new data (Blender's "New Data" translation toggle).
            material = bpy.data.materials.new(image.name + " " + data("Material"))
        elif self.kind == 'COPY':
            material = self.source_material.copy()
        else:
            material = self.source_material

        edit = MaterialEdit(material, created=self.kind != 'INPLACE')
        try:
            material.use_nodes = True
            tree = material.node_tree
            # Enabling nodes for a formerly non-node material may create the
            # default shader/output. Include those in a failed-edit rollback.
            edit._remember_new_nodes()
            shader = _target_principled(tree)
            base_color = _socket(shader, 'Base Color')
            alpha = _socket(shader, 'Alpha')
            edit._remember_inputs(base_color, alpha)

            texture = tree.nodes.new('ShaderNodeTexImage')
            edit._remember_new_nodes()
            texture.image = image
            texture.interpolation = 'Closest'
            texture.location = (shader.location.x - 320, shader.location.y)
            tree.links.new(_socket(texture, 'Color', output=True), base_color)
            tree.links.new(_socket(texture, 'Alpha', output=True), alpha)

            for node in tree.nodes:
                node.select = node == texture
            tree.nodes.active = texture

            if self.kind == 'FRESH':
                prop = material.bl_rna.properties.get('surface_render_method')
                if prop and 'DITHERED' in {item.identifier for item in prop.enum_items}:
                    material.surface_render_method = 'DITHERED'
            return edit
        except Exception as exc:
            try:
                edit.rollback()
            except Exception as cleanup_error:
                raise RuntimeError(
                    rpt("{}; an error occurred while restoring the material: {}").format(exc, cleanup_error)
                ) from exc
            raise


def plan_material(material, *, create_new=False, new_plane=False, force_copy=False):
    """Read-only preflight for a fresh, copied or in-place material edit.

    A plane receives a copy of the source material when no fresh material is
    requested. Shared or library materials are copied for an existing object,
    too, so this workflow does not edit other objects' shared material graph.
    """
    if create_new or material is None:
        return MaterialPlan(material, 'FRESH')

    tree = material.node_tree
    if material.use_nodes or (tree and tree.nodes):
        _target_principled(tree)
    kind = 'COPY' if force_copy or new_plane or material.users > 1 or material.library else 'INPLACE'
    return MaterialPlan(material, kind)
