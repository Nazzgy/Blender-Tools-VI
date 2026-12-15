"""Vehicle export helpers for Blender corner attributes and measured ZFT UV formats."""
import math
import struct


def texture_uv_binding(mesh, image_node):
    """Resolve the UV layer and a constant axis-aligned Point mapping."""
    vector = image_node.inputs["Vector"]
    scale, offset = (1.0, 1.0), (0.0, 0.0)
    if vector.is_linked and vector.links[0].from_node.type == "MAPPING":
        mapping = vector.links[0].from_node
        if (getattr(mapping, "vector_type", None) != "POINT"
                or not mapping.inputs["Vector"].is_linked
                or any(mapping.inputs[k].is_linked for k in ("Scale", "Location", "Rotation"))
                or any(mapping.inputs["Rotation"].default_value)):
            raise ValueError("Bake rotated or driven texture coordinates before export")
        scale = tuple(mapping.inputs["Scale"].default_value[:2])
        offset = tuple(mapping.inputs["Location"].default_value[:2])
        vector = mapping.inputs["Vector"]
    name = ""
    if vector.is_linked:
        source = vector.links[0].from_node
        if source.type != "UVMAP":
            raise ValueError("Bake transformed texture coordinates before export")
        name = source.uv_map
    for index, layer in enumerate(mesh.uv_layers):
        if (layer.name == name if name else layer.active_render):
            return index, scale, offset
    raise ValueError(f"Missing UV layer: {name or 'active render UV'}")


def texture_uv_index(mesh, image_node):
    """Return only the selected layer for tangent-space checks."""
    return texture_uv_binding(mesh, image_node)[0]


def corners(mesh):
    """Split by position index, polygon material and all UV layers, including seams."""
    mesh.calc_loop_triangles()
    layers = list(mesh.uv_layers)
    indices = {}
    faces = []
    for tri in mesh.loop_triangles:
        face = []
        for vertex, loop in zip(tri.vertices, tri.loops):
            uv = tuple(tuple(layer.data[loop].uv) for layer in layers)
            key = (vertex, tri.material_index, uv)
            face.append(indices.setdefault(key, len(indices)))
        faces.append(face)
    return list(indices), faces


def encode_uv(uv, width):
    """Invert Resource.mesh's V flip. Reject overflow instead of wrapping a triangle."""
    u, v = uv
    v = 1 - v
    if not (math.isfinite(u) and math.isfinite(v)):
        raise ValueError("Non-finite UV")
    if width == 8:
        return struct.pack("<ff", u, v)
    if width != 4:
        raise ValueError("Unsupported UV width")
    if not all(-4 <= x <= 32767 / 8192 for x in (u, v)):
        raise ValueError("UV outside signed fixed-point range")
    return struct.pack("<hh", round(u * 8192), round(v * 8192))
